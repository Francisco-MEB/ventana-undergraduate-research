"""Stand-in for the `config` module rag-api/scripts/build_milvus_db.py imports.

The repo ships no such module, so the builder cannot start without one. Values
come from rag-api/.env; the host is overridable because the builder runs on the
host while the API runs inside compose.
"""
import os
from pathlib import Path

from dotenv import dotenv_values

_env = dotenv_values(Path(__file__).resolve().parents[3] / "rag-api" / ".env")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY") or _env.get("OPENAI_API_KEY")
EMBEDDING_MODEL = _env.get("EMBEDDING_MODEL", "text-embedding-3-large")
EMBEDDING_DIMENSION = int(_env.get("EMBEDDING_DIMENSION", "3072"))
MILVUS_HOST = os.getenv("BUILD_MILVUS_HOST", "localhost")
MILVUS_PORT = os.getenv("BUILD_MILVUS_PORT", "19530")
MILVUS_DATABASE = "colombia_data_qaps"
ABSTRACT_COLLECTION = os.getenv("BUILD_COLLECTION", "source_abstract")
