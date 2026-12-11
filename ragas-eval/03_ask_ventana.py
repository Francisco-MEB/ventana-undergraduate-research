#!/usr/bin/env python3
"""Step 3: ask every kept question to Ventana and to the no-archive baseline.

Only rows marked keep=yes in data/questions_*.csv are sent.

--system ventana:  the real chatbot through POST /api/ask, on its default tool-calling path
                   (the one the website uses; --one-shot for the simpler path). Each answer is
                   saved with the passages Ventana retrieved and its metadata. An answer with
                   no retrieved passages is flagged `retrieval_failed`: Ventana then answers from
                   the model's general knowledge without warning, which is not an archive answer.
                   Retrieval check (no model): each question written from known page(s) is
                   checked for those pages among the retrieved passages.
--system baseline: the same model Ventana wraps (gpt-4o-mini), same temperature, no archive.

Several questions run at once (--workers). Resumable: questions already in
data/answers_<system>.jsonl are skipped. Uses the OpenAI account in rag-api/.env.

Usage:  .venv/bin/python 03_ask_ventana.py --system ventana [--one-shot] [--top-k 5] [--workers 6]
        .venv/bin/python 03_ask_ventana.py --system baseline
        .venv/bin/python 03_ask_ventana.py --system ventana --set v2 --lang es   (deliverable 2:
                 data/v2/questions_<lang>.csv -> data/v2/answers_<system>_<lang>.jsonl)
"""
import argparse
import asyncio
import csv
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx

import common

KEEP = {"yes", "y", "1", "keep", "true", "x"}
CARRY = ["qid", "kind", "category", "expected_behaviour", "question", "reference_answer",
         "source_type", "source_page_id",
         "block", "level", "event", "group", "topic", "rise_codes", "expected", "lang",  # v2 fields
         "figure_id", "book", "pdf_page"]  # d3 fields


def paths(qset: str, lang: str, system: str, stem: str = None):
    """Question files and answer file: v1 = deliverable 1 (data/), v2 = deliverable 2 (data/v2/, one language)."""
    if qset == "v1":
        return sorted(common.DATA.glob("questions_*.csv")), common.DATA / f"answers_{system}.jsonl"
    if stem:  # an extra question set, e.g. matrix2 -> questions_matrix2_<lang>.csv, answers_matrix2_<system>_<lang>.jsonl
        return ([common.DATA / "v2" / f"questions_{stem}_{lang}.csv"],
                common.DATA / "v2" / f"answers_{stem}_{system}_{lang}.jsonl")
    return [common.DATA / "v2" / f"questions_{lang}.csv"], common.DATA / "v2" / f"answers_{system}_{lang}.jsonl"


def kept_questions(files) -> list:
    rows = []
    for path in files:
        with open(path, encoding="utf-8") as f:
            rows += [q for q in csv.DictReader(f) if q["keep"].strip().lower() in KEEP]
    if not rows:
        raise SystemExit(f"No questions marked keep=yes in {[str(f) for f in files]}.")
    return rows


# Experiment variants of Ventana (same code, one setting changed; see rag-api milvus_vector_db.py):
#   ventana_book    second container on :8010 with RETRIEVAL_FILTER='type == "Book"' (Final Report pages only)
#   ventana_hybrid  second container on :8011 with RETRIEVAL_MODE=hybrid (keyword BM25 + embedding, fused)
import os  # noqa: E402
# VENTANA_URLS_<SYSTEM> (comma list) overrides the default URL, e.g. to spread answers over several replicas:
#   VENTANA_URLS_VENTANA=http://localhost:8100,http://localhost:8101
VENTANA_URLS = {"ventana": common.VENTANA_URL, "ventana_book": "http://localhost:8010",
                "ventana_hybrid": "http://localhost:8011",
                # deliverable 3: RETRIEVAL_MODE=qa (paper-style Q-A index) and the same plus VISION=on (figures)
                "ventana_qa": "http://localhost:8020", "ventana_vision": "http://localhost:8021"}
VENTANA_URLS = {k: os.environ.get(f"VENTANA_URLS_{k.upper()}", v) for k, v in VENTANA_URLS.items()}


def ventana_system_prompt() -> str:
    """Ventana's own system prompt for its default tool-calling path (rag-api openai_tools.py)."""
    import re
    src = (common.REPO / "rag-api" / "src" / "adapters" / "external" / "openai_tools.py").read_text(encoding="utf-8")
    return re.search(r'"content": """(You are \'Window to Truth\'.*?)"""', src, re.S).group(1)


def ask_prompt_only(q: dict) -> dict:
    """Prompt-only baseline: gpt-4o-mini with Ventana's system prompt, but no archive and no tools."""
    async def call():
        resp = await common.openai_client().chat.completions.create(
            model=common.BASELINE_MODEL, temperature=common.BASELINE_TEMPERATURE,
            messages=[{"role": "system", "content": ventana_system_prompt()}, {"role": "user", "content": q["question"]}])
        return resp.choices[0].message.content or ""
    return {"answer": asyncio.run(call()), "retrieved_passages": [],
            "metadata": {"model": common.BASELINE_MODEL, "temperature": common.BASELINE_TEMPERATURE,
                         "system_prompt": "Ventana tool-path prompt (openai_tools.py), no archive"}}


def ask_ventana(q: dict, top_k: int, use_tools: bool, url: str = common.VENTANA_URL) -> dict:
    with httpx.Client(timeout=600, headers={"Authorization": f"Bearer {common.ventana_api_key()}"}) as client:
        r = client.post(f"{url}/api/ask",
                        json={"question": q["question"], "use_tools": use_tools, "top_k": top_k})
    r.raise_for_status()
    body = r.json()
    retrieved_ids = [str(p.get("source_id")) for p in body["retrieved_passages"]]
    source_ids = [s for s in (q.get("source_page_id") or "").split(";") if s]
    ranks = [retrieved_ids.index(s) + 1 if s in retrieved_ids else None for s in source_ids]
    return {"answer": body["answer"], "retrieved_passages": body["retrieved_passages"],
            "references": body["references"], "metadata": body["metadata"],
            "source_page_ranks": ranks,
            "source_pages_found": sum(r is not None for r in ranks), "source_pages_total": len(ranks),
            # d3: was the exact figure the question is about among the retrieved passages?
            "figure_found": (any(p.get("figure_id") == q.get("figure_id") for p in body["retrieved_passages"])
                             if q.get("figure_id") else None),
            "retrieval_failed": not body["retrieved_passages"]}


def ask_baseline(q: dict) -> dict:
    async def call():
        resp = await common.openai_client().chat.completions.create(
            model=common.BASELINE_MODEL, temperature=common.BASELINE_TEMPERATURE,
            messages=[{"role": "user", "content": q["question"]}])
        return resp.choices[0].message.content or ""
    return {"answer": asyncio.run(call()), "retrieved_passages": [],
            "metadata": {"model": common.BASELINE_MODEL, "temperature": common.BASELINE_TEMPERATURE}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", choices=["ventana", "baseline", "prompt_only", "ventana_book", "ventana_hybrid",
                                         "ventana_qa", "ventana_vision"], required=True)
    ap.add_argument("--questions", default=None, help="v2 only: question file stem instead of questions_<lang> (e.g. matrix2)")
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--one-shot", action="store_true", help="use Ventana's one-shot path instead of tool calling")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--set", dest="qset", choices=["v1", "v2"], default="v1",
                    help="v1 = deliverable-1 questions (default), v2 = deliverable-2 set in data/v2/")
    ap.add_argument("--lang", choices=["en", "es"], default="en", help="v2 only: English or Spanish version")
    args = ap.parse_args()

    files, out = paths(args.qset, args.lang, args.system, args.questions)
    done = {json.loads(line)["qid"] for line in open(out, encoding="utf-8")} if out.exists() else set()
    todo = [q for q in kept_questions(files) if q["qid"] not in done]
    lock = threading.Lock()

    def run(q: dict) -> None:
        try:
            if args.system.startswith("ventana"):
                urls = [u for u in VENTANA_URLS[args.system].split(",") if u]  # several replicas: spread questions
                result = ask_ventana(q, args.top_k, use_tools=not args.one_shot,
                                     url=urls[sum(map(ord, q["qid"])) % len(urls)])
            else:
                result = ask_prompt_only(q) if args.system == "prompt_only" else ask_baseline(q)
        except Exception as e:
            print(f"{q['qid']}: FAILED {type(e).__name__}: {str(e)[:150]} (rerun to retry)")
            return
        record = {k: q.get(k, "") for k in CARRY} | result
        with lock, open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        note = ""
        if args.system.startswith("ventana"):
            note = f", source pages found {result['source_pages_found']}/{result['source_pages_total']}"
            note += " [RETRIEVAL FAILED: no passages]" if result["retrieval_failed"] else ""
        print(f"{q['qid']}: answered{note}", flush=True)

    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(run, todo))

    answers = [json.loads(line) for line in open(out, encoding="utf-8")]
    print(f"\n{args.system}: {len(answers)} answers in {out}")
    if args.system.startswith("ventana"):
        found = sum(a["source_pages_found"] for a in answers)
        total = sum(a["source_pages_total"] for a in answers)
        print(f"source pages retrieved in top {args.top_k}: {found}/{total}")
        failed = [a["qid"] for a in answers if a.get("retrieval_failed")]
        print(f"answers with no retrieved passages (flagged): {failed or 'none'}")


if __name__ == "__main__":
    main()
