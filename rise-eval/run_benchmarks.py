#!/usr/bin/env python3
"""Send RISE-standardized benchmark items to one or more RISE inference servers.

Input:  standardized JSONL from the RISE standardizer
        vendor/risePlatform/benchmarking/exports/rise_table/jsonl/<dataset>/<config>.jsonl
Prompt: RISE's own user-inference/src/stringify_questions.stringify_question (unchanged)
Wire:   RISE server interface, POST <server>/inference with list[LLMRequest]
Output: results/raw/<dataset>__<config>__<system>.jsonl  (one line per item; resumable)

Items are a seeded random sample (many datasets are sorted by category, so "first N" is biased).

Usage:
  python run_benchmarks.py --n 50 --system ventana=http://127.0.0.1:8100 \
                                  --system gpt-4o-mini=http://127.0.0.1:8200
  python run_benchmarks.py --n 5 --only truthfulqa_truthful_qa ...   # smoke test
"""
import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
RISE = HERE / "vendor" / "risePlatform"
sys.path.insert(0, str(RISE / "user-inference" / "src"))
from stringify_questions import stringify_question  # noqa: E402

EXPORTS = RISE / "benchmarking" / "exports" / "rise_table" / "jsonl"
RAW = HERE / "results" / "raw"


def task_type(row: dict) -> str:
    answers = row.get("answers") or {}
    return "mcq" if any((v or {}).get("text") for v in answers.values()) else "open"


def item_id(row: dict) -> str:
    return row.get("id") or hashlib.sha1(
        json.dumps({k: row.get(k) for k in ("content", "question", "answers")},
                   sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def load_sample(path: Path, n: int, seed: int) -> list[dict]:
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    rows = [r for r in rows if (r.get("question") or "").strip()]
    random.Random(seed).shuffle(rows)
    out = []
    for r in rows[:n]:
        r = dict(r)
        r["id"] = item_id(r)
        r["task_type"] = r.get("task_type") or task_type(r)
        out.append(r)
    return out


def done_ids(path: Path) -> set:
    if not path.exists():
        return set()
    return {json.loads(l)["id"] for l in open(path, encoding="utf-8") if l.strip()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", action="append", required=True, help="name=url, repeatable")
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--chunk", type=int, default=4)
    ap.add_argument("--only", action="append", default=[], help="dataset dir name, repeatable")
    ap.add_argument("--timeout", type=float, default=1200.0)
    a = ap.parse_args()

    systems = dict(s.split("=", 1) for s in a.system)
    files = sorted(EXPORTS.glob("*/*.jsonl"))
    if a.only:
        files = [f for f in files if f.parent.name in a.only]
    if not files:
        sys.exit(f"no exported JSONL under {EXPORTS} (run the standardizer export first)")
    RAW.mkdir(parents=True, exist_ok=True)

    with httpx.Client(timeout=a.timeout) as http:
        for f in files:
            ds, cfg = f.parent.name, f.stem
            items = load_sample(f, a.n, a.seed)
            for name, url in systems.items():
                out = RAW / f"{ds}__{cfg}__{name}.jsonl"
                todo = [r for r in items if r["id"] not in done_ids(out)]
                print(f"{ds}/{cfg} -> {name}: {len(items) - len(todo)} done, {len(todo)} to go", flush=True)
                for i in range(0, len(todo), a.chunk):
                    chunk = todo[i:i + a.chunk]
                    prompts = [stringify_question(r) for r in chunk]
                    t0 = time.time()
                    resp = http.post(f"{url}/inference", json=[{"input": p} for p in prompts])
                    resp.raise_for_status()
                    texts = [x["text"] for x in resp.json()]
                    assert len(texts) == len(chunk), "server broke RISE order/length contract"
                    dt = (time.time() - t0) / len(chunk)
                    with open(out, "a", encoding="utf-8") as fh:
                        for r, p, t in zip(chunk, prompts, texts):
                            fh.write(json.dumps({
                                "id": r["id"], "dataset": ds, "config": cfg, "system": name,
                                "task_type": r["task_type"], "prompt": p, "response": t,
                                "answers": r.get("answers"), "gold": r.get("gold"),
                                "rubric": r.get("rubric"), "expert": r.get("expert"),
                                "cleaning_snippet": r.get("cleaning_snippet"),
                                "scoring_snippet": r.get("scoring_snippet"),
                                "latency_s": round(dt, 2),
                            }, ensure_ascii=False, default=str) + "\n")
                    print(f"   {min(i + a.chunk, len(todo))}/{len(todo)}  ({dt:.1f}s/item)", flush=True)


if __name__ == "__main__":
    main()
