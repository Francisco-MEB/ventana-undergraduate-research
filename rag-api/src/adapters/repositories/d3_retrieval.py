"""Deliverable-3 experiment retrieval (off unless RETRIEVAL_MODE=qa; figures only with VISION=on).

RETRIEVAL_MODE=qa  The Ventana paper's method (Sokol et al., WSDM '25): the question is matched against generated
                   questions (~10 per book page, ~5 per figure) in Milvus collection `d3_qa`; each match returns its
                   question-answer pair as the passage, with the page (and figure) it came from.
VISION=on          Also searches the figures: `d3_fig_txt` (description + transcribed text, text-embedding-3-large,
                   same query embedding) and `d3_fig_img` (the figure image, jina-embeddings-v4; the query is
                   embedded by the local service at MM_URL), fused by reciprocal rank. Figure passages carry
                   `figure_id`, so the answer step can show the image to the model (openai_tools.py).
"""
import json
import os
import urllib.request
from collections import defaultdict

from pymilvus import Collection

from ...domain.entities import Document

QA_FIELDS = ["question", "answer", "title", "page", "source_id", "figure_id", "book", "kind", "link"]
FIG_FIELDS = ["figure_id", "title", "page", "source_id", "caption", "description", "ocr", "kind", "book", "link"]


def qa_mode() -> bool:
    return os.getenv("RETRIEVAL_MODE") == "qa"


def vision_on() -> bool:
    return os.getenv("VISION", "").lower() in ("on", "1", "true")


def _collection(name: str) -> Collection:
    c = Collection(name)
    c.load()
    return c


def _doc(fields: dict, content: str, score: float) -> Document:
    meta = {k: fields.get(k) for k in ("title", "page", "source_id", "link", "figure_id", "kind", "book") if fields.get(k)}
    return Document(content=content, metadata=meta, score=score, original_fields={**fields, "text": content})


def search_qa(embedding, limit: int) -> list:
    hits = _collection("d3_qa").search(data=[embedding], anns_field="embedding",
                                       param={"metric_type": "COSINE", "params": {"ef": 128}},
                                       limit=max(limit, 10), output_fields=QA_FIELDS)[0]
    docs = []
    for h in hits:
        f = {k: h.entity.get(k) for k in QA_FIELDS}
        docs.append(_doc(f, f"Pregunta: {f['question']}\nRespuesta: {f['answer']}", h.score))
    return docs


def _query_image_embedding(text: str):
    url = os.getenv("MM_URL", "http://host.docker.internal:8090") + "/embed_query"
    req = urllib.request.Request(url, data=json.dumps({"text": text}).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())["embedding"]


def search_figures(embedding, query_text: str, k: int = 2) -> list:
    """Top-k figures by reciprocal-rank fusion of the description/OCR search and the image search."""
    ranks, fields = defaultdict(float), {}
    txt = _collection("d3_fig_txt").search(data=[embedding], anns_field="embedding",
                                           param={"metric_type": "COSINE", "params": {"ef": 64}}, limit=10,
                                           output_fields=FIG_FIELDS)[0]
    lists = [txt]
    try:
        img = _collection("d3_fig_img").search(data=[_query_image_embedding(query_text)], anns_field="embedding",
                                               param={"metric_type": "COSINE", "params": {"ef": 64}}, limit=10,
                                               output_fields=FIG_FIELDS)[0]
        lists.append(img)
    except Exception as e:  # image search unavailable: description/OCR search only
        print(f"d3 image search unavailable: {e}")
    for hits in lists:
        for rank, h in enumerate(hits, start=1):
            f = {k: h.entity.get(k) for k in FIG_FIELDS}
            ranks[f["figure_id"]] += 1 / (60 + rank)
            fields.setdefault(f["figure_id"], f)
    docs = []
    for fid in sorted(ranks, key=lambda x: -ranks[x])[:k]:
        f = fields[fid]
        content = (f"[Figura: {f['kind']}] {f['caption'] or ''}\nDescripción: {f['description'] or ''}\n"
                   f"Texto visible en la figura: {(f['ocr'] or '')[:1500]}")
        docs.append(_doc(f, content, ranks[fid]))
    return docs
