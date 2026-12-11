#!/usr/bin/env python3
"""D3 step 10b: map every ingested PDF page (and figure) to the page of Ventana's existing index with the same text.

Some index volumes come from a different edition than the website PDFs (same text, different page layout: e.g. PDF
p.149 of Mi cuerpo es la verdad is index p.97), so page numbers cannot be used. Per book: pick the index title by
vote over 40 sample pages (best word overlap across all index book pages), then match each page to the index page
of that title with the highest word overlap (share of the PDF page's words found on the index page).
Updates data/d3/pages.jsonl and figures.jsonl in place: index_title, index_id, index_overlap, index_ids_partial
(other index pages with overlap >= 0.3, e.g. when one PDF page spans two index pages).
"""
import collections
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
D3 = HERE / "data" / "d3"


def words(t):
    return set(w for w in (t or "").lower().split() if len(w) > 3)


def main() -> None:
    idx = [p for p in json.load(open(HERE.parent / "rag-api" / "data" / "processed_data.json", encoding="utf-8"))
           if p["Type"] == "Book"]
    iw = [(p, words(" ".join(p["Text"].split()))) for p in idx]
    by_title = collections.defaultdict(list)
    for p, w in iw:
        by_title[p["Title"]].append((p, w))
    pages = [json.loads(l) for l in open(D3 / "pages.jsonl", encoding="utf-8")]
    books = collections.defaultdict(list)
    for p in pages:
        books[p["book"]].append(p)
    best_of = {}
    for book, ps in books.items():
        sample = [p for p in ps if len(words(p["text"])) > 60]
        random.Random(13).shuffle(sample)
        votes = collections.Counter()
        for p in sample[:40]:
            w = words(p["text"])
            q, qw = max(iw, key=lambda x: len(w & x[1]))
            if len(w & qw) > 0.5 * len(w):
                votes[q["Title"]] += 1
        title = votes.most_common(1)[0][0] if votes else None
        n = matched = 0
        for p in ps:
            w = words(p["text"])
            p["index_title"], p["index_id"], p["index_overlap"], p["index_ids_partial"] = title, None, 0.0, []
            if not title or len(w) < 15:
                continue
            scored = sorted(((len(w & qw) / len(w), q["ID"]) for q, qw in by_title[title]), reverse=True)
            n += 1
            if scored and scored[0][0] >= 0.5:
                p["index_id"], p["index_overlap"] = scored[0][1], round(scored[0][0], 2)
                matched += 1
            p["index_ids_partial"] = [i for s, i in scored[:4] if s >= 0.3 and i != p["index_id"]]
            best_of[(book, p["page"])] = p
        print(f"{book:28} -> {str(title)[:50]:50} matched {matched}/{n} text pages", flush=True)
    with open(D3 / "pages.jsonl", "w", encoding="utf-8") as f:
        for p in pages:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    figs = [json.loads(l) for l in open(D3 / "figures.jsonl", encoding="utf-8")]
    with open(D3 / "figures.jsonl", "w", encoding="utf-8") as f:
        for g in figs:
            p = best_of.get((g["book"], g["page"]), {})
            g["index_title"], g["index_id"] = p.get("index_title", g.get("index_title")), p.get("index_id")
            f.write(json.dumps(g, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
