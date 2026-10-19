"""Evaluation logging: records the passages retrieved for each answer.

One JSONL file per chat under RETRIEVAL_LOG_DIR (default data/retrieval_log),
one line per answered message. Logging never raises into the request path.
"""

import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional


def _log_dir() -> str:
    return os.getenv("RETRIEVAL_LOG_DIR", "data/retrieval_log")


def passage_record(text: str, title: Any, page: Any, score: Any, **extra) -> Dict[str, Any]:
    """Build one retrieved-passage record."""
    record = {
        "text": text,
        "title": title,
        "page": page,
        "score": float(score) if score is not None else None,
    }
    record.update(extra)
    return record


def log_retrieval(
    chat_id: Any,
    question: str,
    use_tools: bool,
    answer: str,
    references: Optional[List[Dict[str, Any]]],
    passages: List[Dict[str, Any]],
    error: Optional[str] = None,
) -> None:
    """Append one answer with its retrieved passages to the chat's log file."""
    try:
        os.makedirs(_log_dir(), exist_ok=True)
        entry = {
            "timestamp": datetime.now().isoformat(),
            "chat_id": str(chat_id),
            "question": question,
            "use_tools": use_tools,
            "answer": answer,
            "references": references or [],
            "passages": passages,
            "error": error,
        }
        with open(os.path.join(_log_dir(), f"{chat_id}.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    except Exception as e:
        print(f"Retrieval logging failed: {e}")
