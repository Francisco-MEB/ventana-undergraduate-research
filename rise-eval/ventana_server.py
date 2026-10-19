#!/usr/bin/env python3
"""RISE inference server for Ventana a la Verdad.

Implements the RISE server interface (benchmarking/docs/server_interface.md):
  GET  /types      -> {"types": ["text"]}
  POST /inference  -> list[LLMResponse] for a list[LLMRequest], same order and length

Each request becomes one fresh Ventana chat (no history leaks between benchmark items):
  POST {VENTANA}/frontend/chats                       -> chat id
  POST {VENTANA}/frontend/chats/{id}/messages?use_tools=true  {"question": input}
and the bot message `content` is returned as the response text. Ventana itself is not
modified; its model, prompts and temperature are what is being measured.

Every call is also appended to results/ventana_calls.jsonl with the chat id, so answers can
be joined to rag-api/data/retrieval_log/<chat_id>.jsonl (the passages Ventana retrieved).

Run:  python ventana_server.py --port 8100 [--ventana http://localhost:8000/api]
"""
import argparse
import hashlib
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "vendor" / "risePlatform" / "benchmarking"))
from src.common.llm_request import LLMRequest  # noqa: E402
from src.common.llm_response import LLMResponse  # noqa: E402
from src.common.output_types import OutputTypes  # noqa: E402

ERROR_PREFIX = "[VENTANA_ERROR]"
CALL_LOG = HERE / "results" / "ventana_calls.jsonl"
_log_lock = threading.Lock()


def ask_ventana(client: httpx.Client, base: str, prompt: str, use_tools: bool) -> dict:
    """One benchmark item -> one fresh Ventana chat. Returns a call record."""
    rec = {"timestamp": datetime.now().isoformat(),
           "input_sha1": hashlib.sha1(prompt.encode()).hexdigest(),
           "chat_id": None, "status": None, "latency_s": None, "text": "",
           "references": [], "error": None}
    t0 = time.time()
    try:
        chat = client.post(f"{base}/frontend/chats",
                           json={"title": "rise-eval", "session_id": "rise-eval"})
        chat.raise_for_status()
        rec["chat_id"] = chat.json()["id"]
        msg = client.post(f"{base}/frontend/chats/{rec['chat_id']}/messages",
                          params={"use_tools": str(use_tools).lower()},
                          json={"question": prompt})
        rec["status"] = msg.status_code
        msg.raise_for_status()
        body = msg.json()
        rec["text"] = body.get("content") or ""
        rec["references"] = body.get("references") or []
    except Exception as e:  # record, never crash the batch
        rec["error"] = f"{type(e).__name__}: {str(e)[:300]}"
        rec["text"] = f"{ERROR_PREFIX} {rec['error']}"
    rec["latency_s"] = round(time.time() - t0, 2)
    with _log_lock:
        CALL_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(CALL_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    return rec


def build_app(base: str, use_tools: bool, concurrency: int, timeout: float) -> FastAPI:
    app = FastAPI(title="RISE server: Ventana a la Verdad")
    # The Origin header is what /api/frontend/* checks (auth.py validate_origin).
    client = httpx.Client(timeout=timeout, headers={"Origin": "http://localhost:3000"})

    @app.get("/types", response_model=OutputTypes)
    def types():
        return OutputTypes(types=["text"])

    @app.post("/inference", response_model=list[LLMResponse])
    def inference(requests: list[LLMRequest]):
        with ThreadPoolExecutor(concurrency) as pool:
            recs = list(pool.map(lambda r: ask_ventana(client, base, r.input, use_tools), requests))
        return [LLMResponse(text=r["text"], tokens=[]) for r in recs]

    return app


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ventana", default="http://localhost:8000/api")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--no-tools", action="store_true", help="use Ventana's one-shot RAG path")
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--timeout", type=float, default=240.0)
    a = ap.parse_args()
    uvicorn.run(build_app(a.ventana.rstrip("/"), not a.no_tools, a.concurrency, a.timeout),
                host=a.host, port=a.port)


if __name__ == "__main__":
    main()
