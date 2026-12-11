#!/usr/bin/env python3
"""D3 step 12: the held-out test set ("is the overlap cooking the results?").

From the generated pairs (11_qa_pairs.py), sample figures and text pages and hold out ONE pair of each as a test
question. Held-out pairs are never indexed (13_index.py skips them); the page's / figure's other pairs are indexed,
as in the paper. Oversampled so ~150 + ~150 remain after review:
  figures  30 tables, 35 maps, 50 charts, 65 photos (180), only figures with >= 2 pairs
  text     165 pages spread over the 24 books (proportional to pages, >= 3 per book), pages matched to Ventana's
           existing index (so today's Ventana can find them) and with >= 5 pairs
Each candidate keeps all its pairs, so the reviewer can swap the held-out pair for another one of the same item.
Spanish is the original; English is a gpt-4o-mini translation (06_build_v2.py prompt, reversed).

Writes data/d3/test_candidates.jsonl (for review) and, after review (--finalize), data/v2/questions_d3_{es,en}.csv
in the D2 question-file format, plus data/d3/held_out.json (pair ids the index must skip).
Usage:  .venv/bin/python d3/12_split.py            # sample candidates
        .venv/bin/python d3/12_split.py --finalize # apply data/d3/review.json, translate, write question files
"""
import argparse
import asyncio
import collections
import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # noqa: E402

D3, V2 = common.DATA / "d3", common.DATA / "v2"
FIG_QUOTA = {"table": 30, "map": 35, "chart": 50, "photo": 65}
TEXT_N = 165
COLUMNS = ["qid", "keep", "notes", "kind", "category", "expected_behaviour", "question", "reference_answer",
           "source_type", "source_title", "source_page", "source_page_id", "block", "level", "event", "group",
           "topic", "rise_codes", "expected", "lang", "figure_id", "book", "pdf_page"]
TO_EN = ("Translate this {what} from Spanish into English. Keep names, numbers and dates exactly as they are. "
         "Reply with the translation only.\n\n{text}")


def load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8")] if path.exists() else []


def sample() -> None:
    rnd = random.Random(13)
    figs = [f for f in load(D3 / "qa_figures.jsonl") if len(f.get("pairs") or []) >= 2]
    pages_meta = {f"{p['book']}_p{p['page']}": p for p in load(D3 / "pages.jsonl")}
    out = []
    for kind, n in FIG_QUOTA.items():
        pool = [f for f in figs if f["kind"] == kind]
        for f in rnd.sample(pool, min(n, len(pool))):
            out.append({"cid": f"f_{f['key']}", "block": "figure", "kind": kind, "figure_id": f["key"], "book": f["book"],
                        "page": f["page"], "index_id": f.get("index_id"), "index_title": f.get("index_title"),
                        "caption": f.get("caption"), "pairs": f["pairs"], "pick": rnd.randrange(len(f["pairs"]))})
    qa = [r for r in load(D3 / "qa_pages.jsonl") if len(r.get("pairs") or []) >= 5
          and pages_meta.get(r["key"], {}).get("index_id")]
    by_book = collections.defaultdict(list)
    for r in qa:
        by_book[r["book"]].append(r)
    total = sum(len(v) for v in by_book.values())
    for book, rows in by_book.items():
        n = max(3, round(TEXT_N * len(rows) / total))
        for r in rnd.sample(rows, min(n, len(rows))):
            m = pages_meta[r["key"]]
            out.append({"cid": f"t_{r['key']}", "block": "text", "kind": "text", "figure_id": "", "book": book,
                        "page": m["page"], "index_id": m["index_id"], "index_title": m["index_title"], "caption": "",
                        "pairs": r["pairs"], "pick": rnd.randrange(len(r["pairs"]))})
    with open(D3 / "test_candidates.jsonl", "w", encoding="utf-8") as f:
        for c in out:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"candidates: {collections.Counter(c['kind'] for c in out)} ({len(out)})")


async def translate_all(texts: list) -> list:
    client, sem = common.openai_client(), asyncio.Semaphore(24)

    async def one(what, t):
        async with sem:
            r = await client.chat.completions.create(model="gpt-4o-mini", temperature=0, messages=[
                {"role": "user", "content": TO_EN.format(what=what, text=t)}])
            return r.choices[0].message.content.strip()
    return await asyncio.gather(*(one(w, t) for w, t in texts))


def finalize() -> None:
    """review.json: {cid: {"keep": bool, "pick": int (optional swap), "q": "...", "a": "..." (optional edits), "note": ""}}"""
    review = json.load(open(D3 / "review.json", encoding="utf-8")) if (D3 / "review.json").exists() else {}
    rows = []
    for c in load(D3 / "test_candidates.jsonl"):
        rv = review.get(c["cid"], {})
        if rv.get("keep") is False:
            continue
        pick = rv.get("pick", c["pick"])
        pair = c["pairs"][pick]
        rows.append(c | {"pick": pick, "q": rv.get("q", pair["q"]), "a": rv.get("a", pair["a"]), "note": rv.get("note", "")})
    en = asyncio.run(translate_all([(w, t) for r in rows for w, t in (("question", r["q"]), ("answer", r["a"]))]))
    held = []
    for lang in ("es", "en"):
        with open(V2 / f"questions_d3_{lang}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            for i, r in enumerate(rows):
                q, a = (r["q"], r["a"]) if lang == "es" else (en[2 * i], en[2 * i + 1])
                w.writerow({"qid": r["cid"], "keep": "yes", "notes": r["note"], "kind": r["block"],
                            "category": r["kind"], "question": q, "reference_answer": a, "source_type": "Book",
                            "source_title": r["index_title"] or "", "source_page": r["page"],
                            "source_page_id": r["index_id"] or "", "block": r["block"], "level": "",
                            "rise_codes": "R", "expected": "answer", "lang": lang, "figure_id": r["figure_id"],
                            "book": r["book"], "pdf_page": r["page"], "expected_behaviour": "", "event": "",
                            "group": "", "topic": r["kind"]})
            if lang == "es":
                held = [f"{r['cid'][2:]}#{r['pick']}" for r in rows]
    json.dump(held, open(D3 / "held_out.json", "w", encoding="utf-8"))
    print(f"test set: {collections.Counter(r['kind'] for r in rows)} ({len(rows)}); held-out pair ids: {len(held)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--finalize", action="store_true")
    finalize() if ap.parse_args().finalize else sample()
