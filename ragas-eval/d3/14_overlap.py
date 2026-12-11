"""Deliverable 3, "is the overlap cooking the results?" (leakage check for the paper-style Q-A index).

The held-out test questions were never indexed, but the *other* questions written for the same page or figure were.
If a test question is almost identical to an indexed question from its own page, the Q-A index can look good just
because the question generator writes similar questions twice. For every test question (Spanish, as indexed) this
records the cosine similarity of its nearest indexed question and whether that neighbour comes from the same
source (same figure, or same book page).

Output: data/d3/overlap.jsonl  {qid, top_sim, top_same_source, top_question, same_source_rank}
Run with the rise-eval venv (pymilvus):  ../rise-eval/.venv/bin/python d3/14_overlap.py
"""
import csv
import json
import sys
from pathlib import Path

from openai import OpenAI
from pymilvus import Collection, connections

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
D3 = ROOT / "data" / "d3"


def main() -> None:
    rows = list(csv.DictReader(open(ROOT / "data" / "v2" / "questions_d3_es.csv", encoding="utf-8")))
    client = OpenAI(api_key=common._env("OPENAI_API_KEY"), base_url=common._env("OPENAI_BASE_URL", "") or None)
    vecs = []
    for i in range(0, len(rows), 64):
        resp = client.embeddings.create(model="text-embedding-3-large", input=[r["question"] for r in rows[i:i + 64]])
        vecs += [d.embedding for d in resp.data]
    connections.connect(host="localhost", port="19530", db_name="colombia_data_qaps")
    col = Collection("d3_qa")
    col.load()
    out = open(D3 / "overlap.jsonl", "w", encoding="utf-8")
    for r, v in zip(rows, vecs):
        hits = col.search([v], "embedding", {"metric_type": "COSINE", "params": {"ef": 128}}, limit=20,
                          output_fields=["question", "figure_id", "book", "page", "kind"])[0]

        def same(h) -> bool:
            if r["figure_id"]:
                return h.entity.get("figure_id") == r["figure_id"]
            return (not h.entity.get("figure_id")) and h.entity.get("book") == r["book"] \
                and str(h.entity.get("page")) == str(r["pdf_page"])
        ranks = [i + 1 for i, h in enumerate(hits) if same(h)]
        top = hits[0]
        out.write(json.dumps({"qid": r["qid"], "top_sim": round(top.distance, 4), "top_same_source": same(top),
                              "top_question": top.entity.get("question"),
                              "same_source_rank": ranks[0] if ranks else None}, ensure_ascii=False) + "\n")
    out.close()
    sims = sorted(json.loads(x)["top_sim"] for x in open(D3 / "overlap.jsonl"))
    print(f"{len(sims)} questions; nearest-indexed-question similarity: min {sims[0]}, median {sims[len(sims)//2]}, "
          f"max {sims[-1]}")


if __name__ == "__main__":
    main()
