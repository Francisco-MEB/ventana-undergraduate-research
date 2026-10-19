#!/usr/bin/env python3
"""Embed rag-api/data/processed_data.json and load it into Milvus.

Why this exists instead of running rag-api/scripts/build_milvus_db.py directly:
that script cannot build an index as shipped. It imports a `config` module the
repo does not contain, and with one supplied (scripts/shim/config.py) its
column-dict `collection.insert()` is rejected by pymilvus ("id field should be a
int64, but got a list"); the error is swallowed and it reports success with 0
entities. It also substitutes a zero vector whenever an embedding call fails.

This script reproduces what that builder intends, field for field:
  - collection `source_abstract`, same schema (build_milvus_db.py:113-121)
  - same text cleaning before embedding (newlines -> spaces, strip)
  - same model (text-embedding-3-large, 3072 dims, no `dimensions` override)
  - same index (HNSW, COSINE, M=8, efConstruction=200)
Differences: batched embedding requests with retries, an on-disk embedding cache
so the run is resumable, and a hard failure instead of zero vectors.

Usage:
  python 02_build_index.py --embed            # calls OpenAI (costs money), resumable
  python 02_build_index.py --load --drop      # writes Milvus, replacing the collection
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from dotenv import dotenv_values

REPO = Path(__file__).resolve().parents[2]
DATA = REPO / "rag-api" / "data" / "processed_data.json"
CACHE = Path(__file__).resolve().parents[1] / "data" / "embeddings"
ENV = dotenv_values(REPO / "rag-api" / ".env")
MODEL = ENV.get("EMBEDDING_MODEL", "text-embedding-3-large")
DIM = int(ENV.get("EMBEDDING_DIMENSION", "3072"))
DATABASE = "colombia_data_qaps"
COLLECTION = "source_abstract"
EMBED_BATCH = 64          # ~47k tokens per request at the corpus mean of 737
SHARD = 4096              # records per cache file


def clean(text):
    return (text or "Empty content").replace("\n", " ").strip()


def embed(args):
    from openai import OpenAI

    # OPENAI_BASE_URL lets an OpenRouter key work (it serves text-embedding-3-large at 3072 dims).
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY") or ENV.get("OPENAI_API_KEY"),
                    base_url=os.getenv("OPENAI_BASE_URL") or ENV.get("OPENAI_BASE_URL"),
                    max_retries=8)
    data = json.load(open(DATA, encoding="utf-8"))
    CACHE.mkdir(parents=True, exist_ok=True)
    usage_path = CACHE / "usage.json"
    usage = json.load(open(usage_path)) if usage_path.exists() else {"tokens": 0}

    def one_batch(texts):
        resp = client.embeddings.create(input=texts, model=MODEL)
        return [d.embedding for d in resp.data], resp.usage.total_tokens

    shards = range(0, len(data), SHARD)
    for start in shards:
        path = CACHE / f"emb_{start:06d}.npy"
        if path.exists():
            continue
        texts = [clean(r["Text"]) for r in data[start:start + SHARD]]
        batches = [texts[i:i + EMBED_BATCH] for i in range(0, len(texts), EMBED_BATCH)]
        t0 = time.time()
        with ThreadPoolExecutor(args.workers) as pool:
            results = list(pool.map(one_batch, batches))
        vecs = np.array([v for r, _ in results for v in r], dtype=np.float32)
        assert vecs.shape == (len(texts), DIM), vecs.shape
        assert np.all(np.linalg.norm(vecs, axis=1) > 0.5), "degenerate embedding returned"
        tmp = path.with_suffix(".tmp.npy")
        np.save(tmp, vecs)
        tmp.rename(path)
        usage["tokens"] += sum(t for _, t in results)
        json.dump(usage, open(usage_path, "w"))
        print(f"embedded {start + len(texts)}/{len(data)}  "
              f"({time.time() - t0:.0f}s, {usage['tokens']:,} tokens, "
              f"${usage['tokens'] / 1e6 * 0.13:.2f} so far)", flush=True)
    print("embedding complete")


def load(args):
    from pymilvus import (Collection, CollectionSchema, DataType, FieldSchema,
                          connections, db, utility)

    data = json.load(open(DATA, encoding="utf-8"))
    missing = [s for s in range(0, len(data), SHARD) if not (CACHE / f"emb_{s:06d}.npy").exists()]
    if missing:
        sys.exit(f"{len(missing)} embedding shards missing; run --embed first")

    connections.connect(host=args.host, port=args.port)
    # The API reads from this database (milvus_vector_db.py:41); the repo builder never selects it.
    if DATABASE not in db.list_database():
        db.create_database(DATABASE)
    db.using_database(DATABASE)
    if utility.has_collection(COLLECTION):
        n = Collection(COLLECTION).num_entities
        if not args.drop:
            sys.exit(f"collection {COLLECTION} already exists with {n} entities; pass --drop to replace it")
        utility.drop_collection(COLLECTION)
        print(f"dropped existing {COLLECTION} ({n} entities)")

    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=False),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=DIM),
        FieldSchema(name="source_id", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="link", dtype=DataType.VARCHAR, max_length=2048),
        FieldSchema(name="page", dtype=DataType.INT64),
        FieldSchema(name="text", dtype=DataType.VARCHAR, max_length=65535),
        FieldSchema(name="title", dtype=DataType.VARCHAR, max_length=2048),
        FieldSchema(name="type", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="dynamic_field", dtype=DataType.JSON),
    ]
    col = Collection(name=COLLECTION, schema=CollectionSchema(fields, f"Collection {COLLECTION}"))

    for start in range(0, len(data), SHARD):
        vecs = np.load(CACHE / f"emb_{start:06d}.npy")
        chunk = data[start:start + SHARD]
        assert len(vecs) == len(chunk)
        for i in range(0, len(chunk), 256):
            rows = [{
                "id": start + i + j,
                "embedding": vecs[i + j].tolist(),
                "source_id": str(r["ID"]),
                "link": r["Link"] or "",
                "page": int(r["Page"] or 0),
                "text": r["Text"],
                "title": r["Title"] or "",
                "type": r["Type"] or "",
                "dynamic_field": {},
            } for j, r in enumerate(chunk[i:i + 256])]
            col.insert(rows)
        print(f"inserted {start + len(chunk)}/{len(data)}", flush=True)

    col.flush()
    col.create_index("embedding", {"metric_type": "COSINE", "index_type": "HNSW",
                                   "params": {"M": 8, "efConstruction": 200}})
    utility.wait_for_index_building_complete(COLLECTION)
    col.load()
    print(f"collection loaded with {col.num_entities} entities (expected {len(data)})")
    assert col.num_entities == len(data)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--embed", action="store_true")
    ap.add_argument("--load", action="store_true")
    ap.add_argument("--drop", action="store_true", help="replace an existing collection")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", default="19530")
    a = ap.parse_args()
    if a.embed:
        embed(a)
    if a.load:
        load(a)
