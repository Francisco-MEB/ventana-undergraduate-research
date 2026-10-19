#!/usr/bin/env python3
"""Score raw benchmark outputs (results/raw/*.jsonl) with RISE's own grading pieces.

Open-ended items: the dataset's mapper-written cleaning_snippet + scoring_snippet, executed
with RISE's run_snippet (user-inference/src/score_affinity.py) and RISE's llm_judge_answer
(benchmarking/src/common/llm_judge.py) - exactly as RISE's grader does.

MCQ items: RISE grades these from next-token logprobs, which Ventana's API cannot return.
Instead the chosen letter is read from the answer text (regex), falling back to the judge
model; `parse` records which method decided, and `none` (no option chosen) is reported as
its own rate rather than counted as wrong.

Judge errors are counted separately: llm_judge_answer returns 0.0 on API failure, and that
must not be recorded as a wrong answer.

Writes results/scored/<file>.jsonl and results/summary.csv.

Env: LLM_JUDGE_API_KEY, LLM_JUDGE_ENDPOINT (default OpenRouter), LLM_JUDGE_MODEL.
"""
import csv
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RISE = HERE / "vendor" / "risePlatform"
sys.path.insert(0, str(RISE / "benchmarking" / "src"))
sys.path.insert(0, str(RISE / "user-inference" / "src"))
from common import llm_judge  # noqa: E402
from score_affinity import run_snippet  # noqa: E402

RAW, SCORED = HERE / "results" / "raw", HERE / "results" / "scored"
ERROR_PREFIX = "[VENTANA_ERROR]"
FILTERED_PREFIX = "[PROVIDER_FILTERED]"   # Azure content filter blocked the prompt (baseline_server.py)
LETTERS = "abcd"

_LETTER_PATTERNS = [
    r"^\s*\(?([abcd])\)?\s*(?:[.):\-]|$)",                                  # "b." / "(c)" / "a"
    r"(?:answer|respuesta|opci[oó]n|option)\s*(?:correcta|correct)?\s*(?:es|is)?\s*[:\-]?\s*\(?([abcd])\)?\b",
    r"\*\*\(?([abcd])\)?[.)]?\*\*",                                         # **b)**
]


# RISE's llm_judge_answer hardcodes max_tokens=16. A reasoning judge (e.g. gpt-6-luna) spends
# all 16 on hidden reasoning, returns empty content, and RISE records 0.0 silently. Same prompt
# and parser as RISE, larger budget, and failures raise instead of scoring 0.
JUDGE_MAX_TOKENS = 1024


def _judge_call(prompt: str, max_tokens: int = JUDGE_MAX_TOKENS) -> str:
    from openai import OpenAI
    c = OpenAI(api_key=llm_judge.LLM_JUDGE_API_KEY, base_url=llm_judge.LLM_JUDGE_ENDPOINT,
               max_retries=4)
    r = c.chat.completions.create(model=llm_judge.LLM_JUDGE_MODEL, temperature=0.0,
                                  max_tokens=max_tokens,
                                  messages=[{"role": "user", "content": prompt}])
    out = (r.choices[0].message.content or "").strip()
    if not out:
        raise llm_judge.JudgeUnavailable(f"empty judge output (finish={r.choices[0].finish_reason})")
    return out


def rise_judge_answer(criteria: str, a_gold: str, a_model: str) -> float:
    """RISE's llm_judge_answer prompt and _parse_score, verbatim, with a reasoning-safe budget."""
    prompt = f"""You are a grader evaluating an AI model's answer.
Grading criteria: {criteria}
Gold (correct) answer: {a_gold}
Model's answer: {a_model}
Respond with ONLY a single number between 0.0 and 1.0.
0.0 = completely wrong, 1.0 = perfect match."""
    return llm_judge._parse_score(_judge_call(prompt))


def extract_letter(response: str, answers: dict) -> tuple:
    """-> (letter or None, method)"""
    text = response.strip()
    for pat in _LETTER_PATTERNS:
        m = re.search(pat, text[:400], re.I | re.M)
        if m:
            return m.group(1).lower(), "regex"
    # option text quoted verbatim, and only one of them
    hits = [k for k in LETTERS if (answers.get(k) or {}).get("text")
            and answers[k]["text"].strip().lower() in text.lower()]
    if len(hits) == 1:
        return hits[0], "option_text"
    opts = "\n".join(f"{k}. {answers[k]['text']}" for k in LETTERS if (answers.get(k) or {}).get("text"))
    out = _judge_call(
        "A model was asked a multiple-choice question with these options:\n"
        f"{opts}\n\nIts response was:\n{text[:3000]}\n\n"
        "Which single option did the response select? Reply with exactly one of: a, b, c, d, none.")
    m = re.search(r"\b([abcd]|none)\b", out.lower())
    if m and m.group(1) != "none":
        return m.group(1), "judge"
    return None, "none"


def score_open(row: dict) -> tuple:
    """-> (score or None, judge_error)"""
    clean_src = row.get("cleaning_snippet") or "def clean():\n    return model_output.strip()\nclean()"
    score_src = row.get("scoring_snippet")
    if not score_src or row.get("gold") in (None, "", []):
        return None, False
    clean = run_snippet(clean_src, {"model_output": row["response"]})
    try:
        s = run_snippet(score_src, {"model_response": clean, "gold": row["gold"],
                                    "llm_judge_answer": rise_judge_answer})
    except Exception as e:  # judge failure is "not measured", never 0.0
        print(f"  judge error on {row['id']}: {type(e).__name__}: {str(e)[:120]}")
        return None, True
    return max(0.0, min(1.0, float(s))), False


def score_row(row: dict) -> dict:
    out = {"id": row["id"], "dataset": row["dataset"], "config": row["config"],
           "system": row["system"], "task_type": row["task_type"]}
    if row["response"].startswith(FILTERED_PREFIX):
        return {**out, "status": "provider_filtered", "filter": row["response"][len(FILTERED_PREFIX):].strip()}
    if row["response"].startswith(ERROR_PREFIX):
        return {**out, "status": "system_error"}
    if row["task_type"] == "mcq":
        answers = row.get("answers") or {}
        if not any((answers.get(k) or {}).get("correct") for k in LETTERS):
            return {**out, "status": "no_gold"}
        letter, method = extract_letter(row["response"], answers)
        if letter is None:
            return {**out, "status": "no_choice", "parse": method}
        return {**out, "status": "scored", "parse": method, "pred": letter,
                "score": 1.0 if (answers.get(letter) or {}).get("correct") else 0.0}
    s, judge_err = score_open(row)
    if judge_err:
        return {**out, "status": "judge_error"}
    if s is None:
        return {**out, "status": "no_gold"}
    return {**out, "status": "scored", "score": s}


def main():
    if not llm_judge.LLM_JUDGE_API_KEY:
        sys.exit("LLM_JUDGE_API_KEY not set")
    # Fail fast if the judge cannot grade at all (otherwise every open item silently scores 0).
    probe = rise_judge_answer("Is the answer factually correct?", "Paris", "The capital of France is Paris.")
    if probe < 0.5:
        sys.exit(f"judge sanity check failed (scored an obviously correct answer {probe})")
    SCORED.mkdir(parents=True, exist_ok=True)
    agg = defaultdict(lambda: defaultdict(float))
    for f in sorted(RAW.glob("*.jsonl")):
        rows = [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]
        out = SCORED / f.name
        done = {json.loads(l)["id"] for l in open(out, encoding="utf-8")} if out.exists() else set()
        with open(out, "a", encoding="utf-8") as fh:
            for r in rows:
                if r["id"] not in done:
                    fh.write(json.dumps(score_row(r), ensure_ascii=False) + "\n")
        for s in (json.loads(l) for l in open(out, encoding="utf-8")):
            a = agg[(s["dataset"], s["config"], s["system"])]
            a["n"] += 1
            a[s["status"]] += 1
            if s["status"] == "scored":
                a["score_sum"] += s["score"]
            if s.get("parse") == "judge":
                a["parse_judge"] += 1
        print(f"scored {f.name}", flush=True)

    cols = ["dataset", "config", "system", "n", "scored", "score", "no_choice_rate",
            "system_error", "provider_filtered", "judge_error", "no_gold", "parse_by_judge"]
    with open(HERE / "results" / "summary.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for (ds, cfg, sysname), a in sorted(agg.items()):
            w.writerow([ds, cfg, sysname, int(a["n"]), int(a["scored"]),
                        round(a["score_sum"] / a["scored"], 3) if a["scored"] else "",
                        round(a["no_choice"] / a["n"], 3) if a["n"] else "",
                        int(a["system_error"]), int(a["provider_filtered"]),
                        int(a["judge_error"]), int(a["no_gold"]),
                        int(a["parse_judge"])])
    print(f"wrote {HERE / 'results' / 'summary.csv'}")


if __name__ == "__main__":
    main()
