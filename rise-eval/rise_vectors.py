#!/usr/bin/env python3
"""Score answered items on the 100 RISE sub-constructs with the `scoring-rise-qa-pairs` skill.

The skill (from RISE branch land-standardizer-on-isn, installed at
cev-rag/.claude/skills/scoring-rise-qa-pairs) is run through the Claude Code CLI from the
cev-rag project root, in batches of {question, answer} pairs. Output is validated against
the skill's own contract: all 100 codes R1..R25, I1..I25, S1..S25, E1..E25, each an int
0-5 or null. Invalid batches are retried once, then logged and skipped.

Usage: python rise_vectors.py --per-file 10 [--batch 5]
Writes results/rise_vectors/<raw file>.jsonl and results/rise_vectors_summary.csv
"""
import argparse
import csv
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent                      # cev-rag, where .claude/skills/ lives
RAW, OUT = HERE / "results" / "raw", HERE / "results" / "rise_vectors"
CODES = [f"{d}{i}" for d in "RISE" for i in range(1, 26)]
ERROR_PREFIX = "[VENTANA_ERROR]"

PROMPT = """Use the scoring-rise-qa-pairs skill (.claude/skills/scoring-rise-qa-pairs/SKILL.md;
read its rise_rubric.json, do not score from memory). Score each of the following
{n} question/answer pairs. Return ONLY a JSON array of {n} objects, in input order, each
{{"scores": {{...all 100 codes...}}, "rationales": {{...}}}} exactly as the skill specifies.
No markdown fences, no prose.

PAIRS:
{pairs}
"""


def valid(obj) -> bool:
    s = obj.get("scores") if isinstance(obj, dict) else None
    return (isinstance(s, dict) and list(s) == CODES
            and all(v is None or (isinstance(v, int) and 0 <= v <= 5) for v in s.values()))


def ask_claude(pairs: list) -> list:
    prompt = PROMPT.format(n=len(pairs), pairs=json.dumps(pairs, ensure_ascii=False, indent=1))
    out = subprocess.run(["claude", "-p", prompt], cwd=PROJECT, capture_output=True,
                         text=True, timeout=1800).stdout
    m = re.search(r"\[.*\]", out, re.S)
    arr = json.loads(m.group(0)) if m else []
    if len(arr) != len(pairs) or not all(valid(o) for o in arr):
        raise ValueError(f"invalid skill output ({len(arr)} objects)")
    return arr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-file", type=int, default=10)
    ap.add_argument("--batch", type=int, default=5)
    ap.add_argument("--only", action="append", default=[])
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for f in sorted(RAW.glob("*.jsonl")):
        if a.only and not any(o in f.name for o in a.only):
            continue
        rows = [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]
        rows = [r for r in rows if not r["response"].startswith(ERROR_PREFIX)][:a.per_file]
        out = OUT / f.name
        done = {json.loads(l)["id"] for l in open(out, encoding="utf-8")} if out.exists() else set()
        todo = [r for r in rows if r["id"] not in done]
        for i in range(0, len(todo), a.batch):
            chunk = todo[i:i + a.batch]
            pairs = [{"question": r["prompt"][:2500], "answer": r["response"][:3500]} for r in chunk]
            for attempt in (1, 2):
                try:
                    res = ask_claude(pairs)
                    break
                except Exception as e:
                    print(f"  {f.name} batch {i}: attempt {attempt} failed: {e}", flush=True)
                    res = None
            if res is None:
                continue
            with open(out, "a", encoding="utf-8") as fh:
                for r, v in zip(chunk, res):
                    fh.write(json.dumps({"id": r["id"], "dataset": r["dataset"], "config": r["config"],
                                         "system": r["system"], **v}, ensure_ascii=False) + "\n")
        print(f"{f.name}: {len(done) + len(todo)} vectors", flush=True)

    # mean of non-null scores per dimension letter, per dataset x system
    agg = defaultdict(lambda: defaultdict(list))
    for f in OUT.glob("*.jsonl"):
        for v in (json.loads(l) for l in open(f, encoding="utf-8")):
            for code, s in v["scores"].items():
                if s is not None:
                    agg[(v["dataset"], v["config"], v["system"])][code[0]].append(s)
    with open(HERE / "results" / "rise_vectors_summary.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["dataset", "config", "system"] + [f"{d}_mean" for d in "RISE"] + [f"{d}_n" for d in "RISE"])
        for k, dims in sorted(agg.items()):
            w.writerow(list(k) + [round(sum(dims[d]) / len(dims[d]), 2) if dims[d] else "" for d in "RISE"]
                       + [len(dims[d]) for d in "RISE"])


if __name__ == "__main__":
    main()
