#!/usr/bin/env python3
"""Step 8: find and classify unsupported claims (deliverable 2, item 2).

Unsupported claims:
  Ventana   claims the RAGAS faithfulness judge marked as not supported by the passages Ventana retrieved.
  Baseline  claims the RAGAS factual-correctness judge marked as not supported by the reference answer
            (the baseline retrieves nothing, so the reference is the only thing to check against).
Each claim is then checked with RAGAS's own NLI step (the library Faithfulness `_create_verdicts`,
unchanged) against wider evidence, in order:
  1. in_source_page        supported by the archive page(s) the question was written from
                           (for Ventana: true, but those pages were not retrieved)
  2. elsewhere_in_archive  supported by one of the 5 archive pages closest to the claim in Ventana's
                           own index (text-embedding-3-large, same Milvus collection)
  3. not_found_in_archive  supported by neither: invented, or at least not traceable to the archive
A judge-error estimate comes from a hand check of a sample (data/v2/unsupported_review.csv).

Two passes, because pymilvus lives in rise-eval's environment:
  ../rise-eval/.venv/bin/python 08_unsupported_claims.py --search   # claim -> top-5 archive pages
  .venv/bin/python 08_unsupported_claims.py                         # NLI checks, writes results
Writes data/v2/unsupported_claims.jsonl and data/v2/unsupported_review.csv.
"""
import argparse
import asyncio
import csv
import json
import random

import common

V2 = common.DATA / "v2"
LANGS = ("en", "es")


def load(path) -> list:
    return [json.loads(line) for line in open(path, encoding="utf-8")] if path.exists() else []


def judge_tag() -> str:
    return common.JUDGE_MODEL.replace("/", "_").replace(":", "_")


def latest_scores(system: str, lang: str) -> dict:
    """(qid, metric) -> last record with a value (failed attempts are retried and appended)."""
    out = {}
    for r in load(V2 / f"scores_{system}_{lang}__{judge_tag()}.jsonl"):
        if r["value"] is not None or (r["qid"], r["metric"]) not in out:
            out[(r["qid"], r["metric"])] = r
    return out


def unsupported() -> list:
    rows = []
    for lang in LANGS:
        for system, metric, direction in (("ventana", "faithfulness", None),
                                          ("baseline", "factual_correctness", "answer_claim_vs_reference")):
            for (qid, m), r in latest_scores(system, lang).items():
                if m != metric:
                    continue
                for i, c in enumerate(r.get("claims") or []):
                    if c["supported"] or (direction and c.get("direction") != direction):
                        continue
                    rows.append({"id": f"{system}:{lang}:{qid}:{i}", "system": system, "lang": lang, "qid": qid,
                                 "claim": c["claim"], "judge_reason": c["reason"], "checked_against": metric})
    return rows


def search(rows: list) -> None:
    from openai import OpenAI
    from pymilvus import Collection, connections, db
    client = OpenAI(api_key=common._env("OPENAI_API_KEY"), base_url=common._env("OPENAI_BASE_URL", "") or None)
    connections.connect(host="localhost", port="19530")
    db.using_database("colombia_data_qaps")
    col = Collection("source_abstract")
    col.load()
    out = {}
    for i in range(0, len(rows), 64):
        batch = rows[i:i + 64]
        vecs = [d.embedding for d in client.embeddings.create(model="text-embedding-3-large",
                                                               input=[r["claim"] for r in batch]).data]
        hits = col.search(vecs, "embedding", {"metric_type": "COSINE", "params": {"ef": 256}}, limit=5,
                          output_fields=["source_id", "text"])
        for r, hs in zip(batch, hits):
            out[r["id"]] = [{"source_id": str(h.entity.get("source_id")), "text": h.entity.get("text")} for h in hs]
    json.dump(out, open(V2 / "unsupported_search.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(f"searched {len(out)} claims -> data/v2/unsupported_search.json")


async def classify(rows: list, workers: int) -> None:
    from recording_metrics import RecordingFaithfulness
    nli = RecordingFaithfulness(llm=common.judge_llm())
    pages = {p["page_id"]: p["text"] for p in load(V2 / "source_pages.jsonl")}
    questions = {(q["qid"], lang): q for lang in LANGS
                 for q in csv.DictReader(open(V2 / f"questions_{lang}.csv", encoding="utf-8"))}
    found = json.load(open(V2 / "unsupported_search.json", encoding="utf-8"))
    sem = asyncio.Semaphore(workers)

    async def supported(claim: str, context: str):
        out = await nli._create_verdicts([claim], context)
        s = out.statements[0] if out.statements else None
        return (bool(s.verdict), s.reason) if s else (False, "no verdict")

    async def one(r: dict) -> dict:
        async with sem:
            q = questions[(r["qid"], r["lang"])]
            src = "\n".join(pages[s] for s in q["source_page_id"].split(";") if s in pages)
            try:
                ok, why = await supported(r["claim"], src) if src else (False, "no source page")
                if ok:
                    return {**r, "class": "in_source_page", "evidence": q["source_page_id"], "nli_reason": why}
                near = found.get(r["id"], [])
                ok, why = await supported(r["claim"], "\n".join(p["text"] for p in near)) if near else (False, "")
                if ok:
                    return {**r, "class": "elsewhere_in_archive",
                            "evidence": ";".join(p["source_id"] for p in near), "nli_reason": why}
                return {**r, "class": "not_found_in_archive", "evidence": "", "nli_reason": why}
            except Exception as e:
                return {**r, "class": None, "error": f"{type(e).__name__}: {str(e)[:200]}"}

    results = await asyncio.gather(*(one(r) for r in rows))
    with open(V2 / "unsupported_claims.jsonl", "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    sample = random.Random(13).sample([r for r in results if r.get("class")], min(20, len(results)))
    with open(V2 / "unsupported_review.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "system", "lang", "qid", "claim", "class", "judge_reason",
                                          "reviewer_verdict (judge_right/judge_wrong)", "reviewer_note"])
        w.writeheader()
        for r in sample:
            w.writerow({k: r.get(k, "") for k in w.fieldnames})
    counts = {}
    for r in results:
        counts.setdefault((r["system"], r["lang"]), {}).setdefault(r.get("class"), 0)
        counts[(r["system"], r["lang"])][r.get("class")] += 1
    print(json.dumps({f"{s}/{l}": c for (s, l), c in counts.items()}, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--search", action="store_true", help="pass 1 (rise-eval venv): archive search per claim")
    ap.add_argument("--workers", type=int, default=24)
    args = ap.parse_args()
    rows = unsupported()
    print(f"{len(rows)} unsupported claims")
    if args.search:
        search(rows)
    else:
        asyncio.run(classify(rows, args.workers))


if __name__ == "__main__":
    main()
