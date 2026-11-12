#!/usr/bin/env python3
"""Step 0: check every connection the pipeline needs, before spending any time on it.

  1. local judge LLM answers in JSON (what RAGAS metrics need)
  2. local embeddings work (what AnswerRelevancy and question generation need)
  3. LangChain path to the local LLM works (what the question generator needs)
  4. Ventana answers through POST /api/ask (skip with --no-ventana while the OpenRouter key is missing)

Usage:  .venv/bin/python 00_smoke.py [--no-ventana]
"""
import argparse
import asyncio
import sys

import httpx
from pydantic import BaseModel

import common


class Capital(BaseModel):
    country: str
    capital: str


async def check_local() -> None:
    llm = common.judge_llm()
    out = await llm.agenerate("What is the capital of Colombia? Reply as JSON.", Capital)
    print(f"[ok] local judge JSON: {out.model_dump()}")

    vec = await common.judge_embeddings().aembed_text("Comisión de la Verdad")
    print(f"[ok] local embeddings: dimension {len(vec)}")

    reply = await common.generator_llm().langchain_llm.ainvoke("Say 'ready' and nothing else.")
    print(f"[ok] generator LLM via LangChain: {reply.content.strip()!r}")


def check_ventana() -> None:
    r = httpx.post(f"{common.VENTANA_URL}/api/ask", timeout=120,
                   headers={"Authorization": f"Bearer {common.ventana_api_key()}"},
                   json={"question": "What is the Colombian Truth Commission?", "top_k": 2})
    r.raise_for_status()
    body = r.json()
    if body["metadata"].get("error") or "couldn't process" in body["answer"]:
        sys.exit(f"[fail] Ventana answered with an error: {body['answer'][:200]}")
    print(f"[ok] Ventana /api/ask: {len(body['retrieved_passages'])} passages, "
          f"{body['metadata']['latency_s']}s, answer starts {body['answer'][:80]!r}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-ventana", action="store_true")
    args = ap.parse_args()
    asyncio.run(check_local())
    if args.no_ventana:
        print("[skip] Ventana check (--no-ventana)")
    else:
        check_ventana()


if __name__ == "__main__":
    main()
