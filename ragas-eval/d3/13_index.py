#!/usr/bin/env python3
"""D3 step 13: build the experiment collections in Ventana's Milvus (existing collections are not touched).

  d3_qa       every generated question (pages ~10, figures ~5) EXCEPT the held-out test pairs, embedded with
              text-embedding-3-large (3,072 dims, as in the paper and Ventana); stored with its answer, book, page,
              Ventana index id (source_id) and figure id.
  d3_fig_txt  one row per figure: caption + description + transcribed text (OCR), text-embedding-3-large.
  d3_fig_img  one row per figure: the image, jina-embeddings-v4 (2,048 dims, from mm_embed.py --embed).

Run in rise-eval's environment (it has pymilvus 2.4):
  ../rise-eval/.venv/bin/python d3/13_index.py [--only qa|fig_txt|fig_img]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from openai import OpenAI
from pymilvus import Collection, CollectionSchema, DataType, FieldSchema, connections, db, utility

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # noqa: E402

D3 = common.DATA / "d3"
LINK = "https://www.comisiondelaverdad.co/hay-futuro-si-hay-verdad"
V = lambda n, length: FieldSchema(n, DataType.VARCHAR, max_length=length)  # noqa: E731


def load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8")] if path.exists() else []


def cut(s, n):
    s = str(s or "")
    while len(s.encode("utf-8")) > n:  # Milvus VARCHAR limits count bytes
        s = s[: int(len(s) * 0.9)]
    return s


def recreate(name, fields, dim):
    if utility.has_collection(name):
        utility.drop_collection(name)
    schema = CollectionSchema([FieldSchema("id", DataType.INT64, is_primary=True, auto_id=True), *fields,
                               FieldSchema("embedding", DataType.FLOAT_VECTOR, dim=dim)])
    c = Collection(name, schema)
    c.create_index("embedding", {"index_type": "HNSW", "metric_type": "COSINE", "params": {"M": 16, "efConstruction": 200}})
    return c


def embed(client, texts):
    out = []
    for i in range(0, len(texts), 512):
        out += [d.embedding for d in client.embeddings.create(model="text-embedding-3-large", input=texts[i:i + 512]).data]
        if (i // 512) % 20 == 0:
            print(f"  embedded {len(out)}/{len(texts)}", flush=True)
    return out


def figure_rows():
    meta = {f["figure_id"]: f for f in load(D3 / "figures.jsonl")}
    return [(meta[r["key"]], r) for r in load(D3 / "qa_figures.jsonl") if r["key"] in meta]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["qa", "fig_txt", "fig_img"], default=None)
    args = ap.parse_args()
    client = OpenAI(api_key=common._env("OPENAI_API_KEY"))
    connections.connect(host="localhost", port="19530")
    db.using_database("colombia_data_qaps")
    held = set(json.load(open(D3 / "held_out.json"))) if (D3 / "held_out.json").exists() else set()
    pages = {f"{p['book']}_p{p['page']}": p for p in load(D3 / "pages.jsonl")}
    fig_fields = [V("figure_id", 128), V("title", 512), V("page", 16), V("source_id", 32), V("caption", 1024),
                  V("description", 4096), V("ocr", 8192), V("kind", 16), V("book", 64), V("link", 256)]

    if args.only in (None, "qa"):
        rows, skipped = [], 0
        for r in load(D3 / "qa_pages.jsonl"):
            p = pages.get(r["key"], {})
            for i, x in enumerate(r.get("pairs") or []):
                if f"{r['key']}#{i}" in held:
                    skipped += 1
                    continue
                rows.append({"pair_id": f"{r['key']}#{i}", "question": x["q"], "answer": x["a"],
                             "title": p.get("index_title") or r["book"], "page": str(r["page"]),
                             "source_id": str(p.get("index_id") or ""), "figure_id": "", "book": r["book"], "kind": "text"})
        for f, r in figure_rows():
            for i, x in enumerate(r.get("pairs") or []):
                if f"{r['key']}#{i}" in held:
                    skipped += 1
                    continue
                rows.append({"pair_id": f"{r['key']}#{i}", "question": x["q"], "answer": x["a"],
                             "title": f.get("index_title") or f["book"], "page": str(f["page"]),
                             "source_id": str(f.get("index_id") or ""), "figure_id": f["figure_id"], "book": f["book"],
                             "kind": f["kind"]})
        print(f"d3_qa: {len(rows)} pairs to index, {skipped} held out (never indexed)", flush=True)
        vecs = embed(client, [r["question"] for r in rows])
        c = recreate("d3_qa", [V("pair_id", 128), V("question", 2048), V("answer", 4096), V("title", 512), V("page", 16),
                               V("source_id", 32), V("figure_id", 128), V("book", 64), V("kind", 16), V("link", 256)], 3072)
        for i in range(0, len(rows), 2000):
            b = rows[i:i + 2000]
            c.insert([[cut(r["pair_id"], 128) for r in b], [cut(r["question"], 2048) for r in b],
                      [cut(r["answer"], 4096) for r in b], [cut(r["title"], 512) for r in b], [r["page"] for r in b],
                      [r["source_id"] for r in b], [r["figure_id"] for r in b], [r["book"] for r in b],
                      [r["kind"] for r in b], [LINK] * len(b), vecs[i:i + 2000]])
        c.flush()
        print(f"d3_qa: {c.num_entities} rows", flush=True)

    def fig_cols(items):
        return [[cut(f["figure_id"], 128) for f, _ in items], [cut(f.get("index_title") or f["book"], 512) for f, _ in items],
                [str(f["page"]) for f, _ in items], [str(f.get("index_id") or "") for f, _ in items],
                [cut(f.get("caption"), 1024) for f, _ in items], [cut(r.get("description"), 4096) for _, r in items],
                [cut(r.get("ocr"), 8192) for _, r in items], [f["kind"] for f, _ in items], [f["book"] for f, _ in items],
                [LINK] * len(items)]

    if args.only in (None, "fig_txt"):
        items = figure_rows()
        vecs = embed(client, [cut(f"{f.get('caption') or ''}\n{r.get('description') or ''}\n{r.get('ocr') or ''}", 30000)
                              for f, r in items])
        c = recreate("d3_fig_txt", fig_fields, 3072)
        c.insert(fig_cols(items) + [vecs])
        c.flush()
        print(f"d3_fig_txt: {c.num_entities} rows", flush=True)

    if args.only in (None, "fig_img"):
        ids = json.load(open(D3 / "fig_img_ids.json"))
        emb = np.load(D3 / "fig_img_emb.npy")
        by = {f["figure_id"]: (f, r) for f, r in figure_rows()}
        keep = [(i, by[fid]) for i, fid in enumerate(ids) if fid in by]
        items = [x for _, x in keep]
        vecs = (emb[[i for i, _ in keep]] / np.linalg.norm(emb[[i for i, _ in keep]], axis=1, keepdims=True)).tolist()
        c = recreate("d3_fig_img", fig_fields, emb.shape[1])
        c.insert(fig_cols(items) + [vecs])
        c.flush()
        print(f"d3_fig_img: {c.num_entities} rows", flush=True)


if __name__ == "__main__":
    main()
