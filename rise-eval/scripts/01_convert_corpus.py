#!/usr/bin/env python3
"""Download rag_processed_data via open_corpus_co_es and convert it to the JSON
layout rag-api/scripts/build_milvus_db.py reads (Text, Title, ID, Type, Link, Page).

Also prints the record count and the text-embedding-3-large cost estimate.
Nothing here calls OpenAI.
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import tiktoken
from open_corpus_co_es.downloader import download_corpus, get_corpus_path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "rag-api" / "data" / "processed_data.json"
PRICE_PER_M = 0.13  # USD per 1M tokens, text-embedding-3-large, standard tier
FIELDS = ["Text", "Title", "ID", "Type", "Link", "Page"]


def main():
    download_corpus("rag_processed_data")
    src = os.path.join(get_corpus_path("rag_processed_data"), "rag_processed_data.parquet")
    df = pd.read_parquet(src)

    # ID goes into a VARCHAR field (source_id) in the Milvus schema, so it must be a string.
    df["ID"] = df["ID"].astype(str)
    df["Page"] = df["Page"].astype(int)
    records = df[FIELDS].to_dict(orient="records")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False)

    enc = tiktoken.get_encoding("cl100k_base")
    # Same cleaning build_milvus_db.get_embedding applies before the API call.
    texts = [t.replace("\n", " ").strip() for t in df["Text"]]
    n = np.array([len(x) for x in enc.encode_batch(texts, disallowed_special=())])

    print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.0f} MB)")
    print(f"records: {len(records)}  by type: {df['Type'].value_counts().to_dict()}")
    print(f"distinct titles: {df['Title'].nunique()}")
    print(f"tokens: total={int(n.sum()):,} mean={n.mean():.0f} max={int(n.max())} (limit 8191)")
    print(f"embedding cost estimate: ${n.sum() / 1e6 * PRICE_PER_M:.2f} "
          f"at ${PRICE_PER_M}/1M tokens (Batch API: half)")


if __name__ == "__main__":
    sys.exit(main())
