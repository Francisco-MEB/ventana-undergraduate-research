"""Keyword (BM25) ranking over the archive, for the hybrid-search experiment (RETRIEVAL_MODE=hybrid).

Not used unless RETRIEVAL_MODE=hybrid is set. Builds an in-memory BM25 index of every page in
processed_data.json on first use (about a minute), so that a question naming an event, place or
group ("Machuca", "Naya", "Rrom") ranks the pages that contain that word, which embedding search
alone often misses. Results are fused with the vector results by reciprocal rank fusion.
"""
import json
import math
import os
import re
import unicodedata
from collections import Counter, defaultdict

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = set("""a al algo como con de del el ella ellos en entre era es esa ese eso esta este esto fue han hay la las
le les lo los mas me mi muy no nos o para pero por que se si sin sobre su sus tambien te tiene un una uno y ya
and are as at be by did does for from had has have how in is it its of on or that the their this to was were what
when where which who whom why with according truth commission colombia colombian""".split())
_INDEX = None


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _tokens(text: str) -> list:
    return [t for t in _TOKEN.findall(_norm(text)) if len(t) > 2 and t not in _STOP]


def _load():
    global _INDEX
    if _INDEX is None:
        path = os.getenv("HYBRID_DATA", "/app/data/processed_data.json")
        docs = json.load(open(path, encoding="utf-8"))
        postings, lengths, ids = defaultdict(list), [], []
        for i, d in enumerate(docs):
            toks = _tokens(d.get("Text", ""))
            lengths.append(len(toks))
            ids.append(str(d["ID"]))
            for t, f in Counter(toks).items():
                postings[t].append((i, f))
        _INDEX = (postings, lengths, ids, sum(lengths) / max(1, len(lengths)), len(docs))
    return _INDEX


def bm25_ids(query: str, k: int = 20, k1: float = 1.2, b: float = 0.75) -> list:
    """source_ids of the k pages with the highest BM25 score for the query."""
    postings, lengths, ids, avg, n = _load()
    scores = defaultdict(float)
    for t in set(_tokens(query)):
        plist = postings.get(t)
        if not plist:
            continue
        idf = math.log(1 + (n - len(plist) + 0.5) / (len(plist) + 0.5))
        for i, f in plist:
            scores[i] += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * lengths[i] / avg))
    return [ids[i] for i, _ in sorted(scores.items(), key=lambda x: -x[1])[:k]]


def rrf(rankings: list, k: int = 60) -> list:
    """Reciprocal rank fusion of several ranked id lists."""
    score = defaultdict(float)
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            score[doc_id] += 1 / (k + rank)
    return [d for d, _ in sorted(score.items(), key=lambda x: -x[1])]
