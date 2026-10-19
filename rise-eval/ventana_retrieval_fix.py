"""The "retrieval-fixed" Ventana variant, applied at run time; rag-api/ is not modified.

Defect (rag-api/src/adapters/repositories/milvus_vector_db.py:132-137): search results are read
with `hit.entity.to_dict()`, which in pymilvus 2.3.7 / 2.4.15 / 3.0.2 (all tested) returns
{"id", "distance", "entity": {...fields...}}. `_extract_content` and `_extract_metadata` look for
`text` / `title` / `page` at the top level, find nothing, and every passage reaches the LLM as
"No content available" with no title or page.

Fix: hand both extractors the nested field dict. Nothing else changes (model, prompts, index,
formatting, citations). Use:  import ventana_retrieval_fix; ventana_retrieval_fix.apply()
"""
from src.adapters.repositories import milvus_vector_db as mvd

_orig_content = mvd.MilvusVectorDatabase._extract_content
_orig_metadata = mvd.MilvusVectorDatabase._extract_metadata


def _fields(doc_dict: dict) -> dict:
    nested = doc_dict.get("entity")
    return {**doc_dict, **nested} if isinstance(nested, dict) else doc_dict


def apply() -> None:
    mvd.MilvusVectorDatabase._extract_content = lambda self, d: _orig_content(self, _fields(d))
    mvd.MilvusVectorDatabase._extract_metadata = lambda self, d: _orig_metadata(self, _fields(d))
