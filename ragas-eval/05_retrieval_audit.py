#!/usr/bin/env python3
"""Step 5: audit the retrieval finding (REPORT.md §6.1 and §8).

Searches Ventana's own Milvus index directly, with Ventana's embedding model, to separate
"the index is broken" from "the search is imprecise":
  1. self-retrieval: is each source page found at rank 1 when searched with its own text?
  2. rank of each question's source page among all 73,560 pages (top 200)
  3. top-5 hit rate by RAGAS query style and by source type
  4. the same search with the questions translated to Spanish (the archive's language)
  5. misses explained by duplicate text: a retrieved passage repeating >30% of the source page

Needs Ventana's Milvus running (docker compose up -d) and the OpenAI key in rag-api/.env.
Cost: well under one cent (embeddings + one short translation per question).
Writes data/retrieval_audit.json and data/questions_es_translation.json.

Usage:  .venv/bin/python 05_retrieval_audit.py   (uses rise-eval's pymilvus 2.4 if run from there)
"""
import collections
import csv
import json
import re

from openai import OpenAI
from pymilvus import Collection, connections, db

import common

MODEL = "text-embedding-3-large"


def main() -> None:
    client = OpenAI(api_key=common._env("OPENAI_API_KEY"), base_url=common._env("OPENAI_BASE_URL", "") or None)
    connections.connect(host="localhost", port="19530")
    db.using_database("colombia_data_qaps")
    col = Collection("source_abstract")
    col.load()

    pages = {json.loads(l)["page_id"]: json.loads(l) for l in open(common.DATA / "pages.jsonl", encoding="utf-8")}
    qs = [q for k in ("single", "multi") for q in csv.DictReader(open(common.DATA / f"questions_{k}.csv", encoding="utf-8"))
          if q["keep"] == "yes"]
    emb = lambda texts: [d.embedding for d in client.embeddings.create(model=MODEL, input=texts).data]

    def ranked_ids(vec, k=200):
        hits = col.search([vec], "embedding", {"metric_type": "COSINE", "params": {"ef": 256}},
                          limit=k, output_fields=["source_id"])[0]
        return [str(h.entity.get("source_id")) for h in hits]

    def source_ranks(vecs):
        out = []
        for v, q in zip(vecs, qs):
            got = ranked_ids(v)
            out += [(got.index(s) + 1 if s in got else None, s, q) for s in q["source_page_id"].split(";") if s]
        return out

    result = {}
    # 1. self-retrieval
    src = sorted({s for q in qs for s in q["source_page_id"].split(";") if s})
    self_rank = [ranked_ids(v, 5)[:1] == [s] for v, s in zip(emb([pages[s]["text"].replace("\n", " ") for s in src]), src)]
    result["self_retrieval_rank1"] = f"{sum(self_rank)}/{len(src)}"

    # 2-3. English questions
    en = source_ranks(emb([q["question"] for q in qs]))
    bucket = lambda r: "1-5" if r and r <= 5 else "6-10" if r and r <= 10 else "11-50" if r and r <= 50 else "51-200" if r else ">200"
    result["rank_distribution_en"] = dict(collections.Counter(bucket(r) for r, _, _ in en))
    groups = collections.defaultdict(lambda: [0, 0])
    for r, s, q in en:
        for key in (f"style={q['query_style'] or 'none'}", f"type={pages[s]['type']}"):
            groups[key][0] += bool(r and r <= 5)
            groups[key][1] += 1
    result["top5_by_group_en"] = {k: f"{h}/{n}" for k, (h, n) in sorted(groups.items())}

    # 4. Spanish questions
    def translate(text):
        r = client.chat.completions.create(model="gpt-4o-mini", temperature=0, messages=[
            {"role": "user", "content": f"Translate this question to Spanish. Reply with the translation only.\n\n{text}"}])
        return r.choices[0].message.content.strip()
    es_q = [translate(q["question"]) for q in qs]
    es = source_ranks(emb(es_q))
    for label, ranks in (("en", en), ("es", es)):
        for t in ("Book", "Interview", None):
            sub = [r for r, s, _ in ranks if t is None or pages[s]["type"] == t]
            result[f"top5_{label}_{t or 'all'}"] = f"{sum(1 for r in sub if r and r <= 5)}/{len(sub)}"
            result[f"top10_{label}_{t or 'all'}"] = f"{sum(1 for r in sub if r and r <= 10)}/{len(sub)}"
    json.dump([{"qid": q["qid"], "question_en": q["question"], "question_es": t} for q, t in zip(qs, es_q)],
              open(common.DATA / "questions_es_translation.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # 5. misses that are duplicate text (from Ventana's actual answers)
    grams = lambda t: (lambda w: {tuple(w[i:i + 8]) for i in range(len(w) - 7)})(re.findall(r"\w+", t.lower()))
    miss = dup = same_doc = 0
    for a in map(json.loads, open(common.DATA / "answers_ventana.jsonl", encoding="utf-8")):
        if a["kind"] == "behaviour":
            continue
        got = [str(p.get("source_id")) for p in a["retrieved_passages"]]
        for s in [x for x in a["source_page_id"].split(";") if x and x not in got]:
            miss += 1
            g = grams(pages[s]["text"])
            dup += max((len(g & grams(p["text"])) / max(1, len(g)) for p in a["retrieved_passages"]), default=0) > 0.3
            same_doc += any(p["title"] == pages[s]["title"] for p in a["retrieved_passages"])
    result["ventana_misses"] = {"missed_source_pages": miss, "duplicate_text_retrieved": dup, "same_document_other_page": same_doc}

    json.dump(result, open(common.DATA / "retrieval_audit.json", "w"), indent=1)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
