"""Chunking strategy and local chunk counting.

OpenAI does the actual splitting server-side, but the API never reports how
many chunks a file produced. We count them locally with the same static
sliding-window rule (window = max_tokens, step = max_tokens - overlap) and
store the number on each vector-store file as the `chunks` attribute, so
totals survive between runs without any local state.
"""

from __future__ import annotations

import math
from functools import lru_cache

import tiktoken


@lru_cache(maxsize=1)
def _encoding() -> tiktoken.Encoding:
    # The tokenizer of OpenAI's text-embedding-3 models (used by file_search).
    return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(_encoding().encode(text))


def chunk_count(n_tokens: int, max_tokens: int, overlap: int) -> int:
    """Number of windows a static strategy produces for a document."""
    if overlap * 2 > max_tokens:
        raise ValueError("overlap must not exceed half of max_tokens")
    if n_tokens <= 0:
        return 0
    if n_tokens <= max_tokens:
        return 1
    step = max_tokens - overlap
    return 1 + math.ceil((n_tokens - max_tokens) / step)


def static_strategy(max_tokens: int, overlap: int) -> dict:
    return {
        "type": "static",
        "static": {"max_chunk_size_tokens": max_tokens, "chunk_overlap_tokens": overlap},
    }
