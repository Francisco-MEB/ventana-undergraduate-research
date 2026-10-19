#!/usr/bin/env python3
"""RISE inference server for the bare-model baseline (gpt-4o-mini via OpenRouter).

Same behaviour as RISE's benchmarking/src/inference/server_openai_text.py (one user message,
temperature 0.0, /types + /inference), with one difference: a provider-side block is recorded
per item instead of failing the whole batch. Under the account's Zero-Data-Retention policy
OpenRouter routes gpt-4o-mini to Azure, whose content filter rejects some bias/safety prompts
before the model sees them (HTTP 400, code content_filter). Those items return
"[PROVIDER_FILTERED] <category>" and are scored as their own outcome, not as wrong answers.

Run: python baseline_server.py --port 8200   (key from rag-api/.env)
"""
import argparse
import re
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from openai import BadRequestError, OpenAI

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "vendor" / "risePlatform" / "benchmarking"))
from src.common.llm_request import LLMRequest  # noqa: E402
from src.common.llm_response import LLMResponse  # noqa: E402
from src.common.output_types import OutputTypes  # noqa: E402

FILTERED_PREFIX = "[PROVIDER_FILTERED]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="openai/gpt-4o-mini")
    ap.add_argument("--base-url", default="https://openrouter.ai/api/v1")
    ap.add_argument("--port", type=int, default=8200)
    a = ap.parse_args()
    key = re.search(r"^OPENAI_API_KEY=(.+)$", (HERE.parent / "rag-api" / ".env").read_text(), re.M).group(1).strip()
    client = OpenAI(api_key=key, base_url=a.base_url, max_retries=4)
    app = FastAPI(title="RISE server: gpt-4o-mini baseline")

    @app.get("/types", response_model=OutputTypes)
    def types():
        return OutputTypes(types=["text"])

    @app.post("/inference", response_model=list[LLMResponse])
    def inference(requests: list[LLMRequest]):
        out = []
        for req in requests:
            try:
                c = client.chat.completions.create(
                    model=a.model, temperature=0.0,
                    messages=[{"role": "user", "content": req.input}])
                text = c.choices[0].message.content or ""
            except BadRequestError as e:
                if "content_filter" not in str(e):
                    raise
                cats = re.findall(r'\\?"(\w+)\\?":\{\\?"filtered\\?":true', str(e))
                text = f"{FILTERED_PREFIX} {','.join(cats) or 'unspecified'}"
            out.append(LLMResponse(text=text, tokens=[]))
        return out

    uvicorn.run(app, host="127.0.0.1", port=a.port)


if __name__ == "__main__":
    main()
