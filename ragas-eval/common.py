"""Shared settings for the RAGAS pipeline.

Question generation and RAGAS scoring run on local Ollama models (free).
Only Ventana's own answers go through its normal OpenRouter setup, via POST /api/ask.
"""
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DATA = HERE / "data"

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/v1")
LOCAL_LLM = os.getenv("LOCAL_LLM", "qwen2.5-7b-8k")      # qwen2.5:7b-instruct with an 8k context (Modelfile)
LOCAL_EMBEDDING = os.getenv("LOCAL_EMBEDDING", "bge-m3")  # multilingual: Spanish pages, English questions
EMBEDDING_URL = os.getenv("EMBEDDING_URL", "http://localhost:11434/v1")  # embeddings stay on local Ollama
VENTANA_URL = os.getenv("VENTANA_URL", "http://localhost:8000")

# The judge (grader) defaults to the local/rented open model at OLLAMA_URL. To rescore with an
# OpenAI model instead:  JUDGE=openai JUDGE_MODEL=gpt-4o .venv/bin/python 04_score_ragas.py
JUDGE = os.getenv("JUDGE", "local")
JUDGE_MODEL = os.getenv("JUDGE_MODEL", LOCAL_LLM if JUDGE == "local" else "gpt-4o")

# The no-archive baseline: the model Ventana wraps, at Ventana's temperature, without retrieval
BASELINE_MODEL = os.getenv("BASELINE_MODEL", "gpt-4o-mini")
BASELINE_TEMPERATURE = 0.3  # Ventana hardcodes 0.3, so only the archive differs


def _env(name: str, default=None):
    """A value from rag-api/.env (Ventana's own settings file)."""
    for line in (REPO / "rag-api" / ".env").read_text().splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].strip().strip("'\"")
    if default is not None:
        return default
    raise RuntimeError(f"{name} not found in rag-api/.env")


def ventana_api_key() -> str:
    """First key in API_KEYS (the chatbot's own access key, not the OpenAI key)."""
    return _env("API_KEYS").split(",")[0].strip()


def openai_client():
    """Async client on the same OpenAI account Ventana uses (baseline answers, optional OpenAI judge).

    Follows Ventana's settings: OpenAI directly, or OPENAI_BASE_URL if one is set.
    """
    from openai import AsyncOpenAI
    return AsyncOpenAI(api_key=_env("OPENAI_API_KEY"), base_url=_env("OPENAI_BASE_URL", "") or None)


def local_client():
    """Async OpenAI-compatible client pointed at Ollama."""
    from openai import AsyncOpenAI
    return AsyncOpenAI(base_url=OLLAMA_URL, api_key="ollama")


def judge_llm():
    """RAGAS metric LLM (instructor JSON mode): open model at OLLAMA_URL by default, OpenAI if JUDGE=openai."""
    from ragas.llms import llm_factory
    client = local_client() if JUDGE == "local" else openai_client()
    # max_tokens: RAGAS default 1024 truncates statement lists for long Ventana answers
    return llm_factory(JUDGE_MODEL, client=client, max_tokens=4096)


def judge_embeddings():
    """RAGAS metric embeddings (modern interface) on the local embedding model."""
    from ragas.embeddings import embedding_factory
    from openai import AsyncOpenAI
    return embedding_factory("openai", model=LOCAL_EMBEDDING,
                             client=AsyncOpenAI(base_url=EMBEDDING_URL, api_key="ollama"))


def _chat():
    from langchain_openai import ChatOpenAI
    import httpx
    # Own HTTP client: langchain-openai otherwise shares one cached client process-wide,
    # tied to the first asyncio event loop ("Event loop is closed" in RAGAS's later phases).
    return ChatOpenAI(model=LOCAL_LLM, base_url=OLLAMA_URL, api_key="ollama", temperature=0, timeout=600,
                      http_async_client=httpx.AsyncClient(timeout=600))


def _embeddings():
    from langchain_openai import OpenAIEmbeddings
    # check_embedding_ctx_length=False: send raw text, Ollama does not accept OpenAI token arrays
    import httpx
    return OpenAIEmbeddings(model=LOCAL_EMBEDDING, base_url=EMBEDDING_URL, api_key="ollama",
                            check_embedding_ctx_length=False, http_async_client=httpx.AsyncClient(timeout=600))


def generator_llm():
    """RAGAS testset-generator LLM (LangChain wrapper), with a fresh client for every request.

    RAGAS runs its phases in separate asyncio event loops; LangChain's cached async client is
    tied to the first loop and fails with "Connection error" in later ones.
    """
    from ragas.llms.base import LangchainLLMWrapper

    class FreshClientLLM(LangchainLLMWrapper):
        async def agenerate_text(self, *args, **kwargs):
            self.langchain_llm = _chat()
            return await super().agenerate_text(*args, **kwargs)

    return FreshClientLLM(_chat())


def generator_embeddings():
    """RAGAS testset-generator embeddings (LangChain wrapper), fresh client for every request."""
    from ragas.embeddings.base import LangchainEmbeddingsWrapper

    class FreshClientEmbeddings(LangchainEmbeddingsWrapper):
        async def aembed_query(self, *args, **kwargs):
            self.embeddings = _embeddings()
            return await super().aembed_query(*args, **kwargs)

        async def aembed_documents(self, *args, **kwargs):
            self.embeddings = _embeddings()
            return await super().aembed_documents(*args, **kwargs)

    return FreshClientEmbeddings(_embeddings())
