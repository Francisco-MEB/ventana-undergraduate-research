#!/usr/bin/env python3
"""Step 1: pick the archive pages that test questions will be written from.

20 Final Report pages (one per volume, from 20 different volumes) and 20 interview pages
(one per transcript, from 20 different transcripts), drawn with a fixed seed so the sample
is reproducible. Skipped: short pages (<250 words), front matter (first 5 pages of a volume),
table-of-contents pages, interview opening pages, and heavily redacted pages.

Reads rag-api/data/processed_data.json (the same pages Ventana's index was built from).
Writes data/pages.jsonl.

Usage:  .venv/bin/python 01_sample_pages.py [--books 20] [--interviews 20] [--seed 13]
"""
import argparse
import json
import random
import re
from collections import defaultdict

import common

MIN_WORDS = 250
MAX_REDACTIONS = 15  # runs of "-----" (names/places removed by the Commission)


def usable(rec: dict) -> bool:
    text, page = rec["Text"], int(rec["Page"])
    if len(text.split()) < MIN_WORDS:
        return False
    if len(re.findall(r"\.{4,}|…{2,}", text)) >= 3:  # table of contents
        return False
    if rec["Type"] == "Book":
        return page > 5
    return page > 1 and len(re.findall(r"-{4,}", text)) <= MAX_REDACTIONS


def pick(records: list, group_key: str, n: int, rng: random.Random) -> list:
    """One random usable page from each of n randomly chosen groups (volumes or transcripts)."""
    groups = defaultdict(list)
    for rec in records:
        if usable(rec):
            groups[rec[group_key]].append(rec)
    chosen = rng.sample(sorted(groups), n)
    return [rng.choice(groups[g]) for g in chosen]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--books", type=int, default=20)
    ap.add_argument("--interviews", type=int, default=20)
    ap.add_argument("--seed", type=int, default=13)
    args = ap.parse_args()

    corpus = json.load(open(common.REPO / "rag-api" / "data" / "processed_data.json", encoding="utf-8"))
    rng = random.Random(args.seed)
    books = pick([r for r in corpus if r["Type"] == "Book"], "Title", args.books, rng)
    interviews = pick([r for r in corpus if r["Type"] == "Interview"], "Link", args.interviews, rng)

    common.DATA.mkdir(exist_ok=True)
    out = common.DATA / "pages.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for rec in books + interviews:
            f.write(json.dumps({
                "page_id": str(rec["ID"]), "type": rec["Type"], "title": rec["Title"],
                "page": int(rec["Page"]), "link": rec["Link"].strip(), "text": rec["Text"],
            }, ensure_ascii=False) + "\n")
    print(f"wrote {out}: {len(books)} report pages, {len(interviews)} interview pages")


if __name__ == "__main__":
    main()
