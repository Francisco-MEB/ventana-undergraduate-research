#!/usr/bin/env python3
"""Run Ventana's own FastAPI app with the retrieval fix applied (see ventana_retrieval_fix.py).

The as-shipped app runs from rag-api/ with `uvicorn main:app`; this runs the identical app,
same .env, same Milvus collection, with only the nested-field lookup corrected.

Usage (from cev-rag/rag-api):  python ../rise-eval/ventana_fixed_backend.py --port 8001
"""
import argparse
import sys
from pathlib import Path

RAG_API = Path(__file__).resolve().parents[1] / "rag-api"
sys.path.insert(0, str(RAG_API))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ventana_retrieval_fix  # noqa: E402

ventana_retrieval_fix.apply()

import uvicorn  # noqa: E402
from main import app  # noqa: E402  (rag-api/main.py, unmodified)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8001)
    uvicorn.run(app, host="127.0.0.1", port=ap.parse_args().port)
