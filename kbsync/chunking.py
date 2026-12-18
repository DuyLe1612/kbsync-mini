"""Chunking strategy and local chunk counting.

OpenAI does the actual splitting server-side, but the API never reports how
many chunks a file produced. We count them locally with the same static
sliding-window rule (window = max_tokens, step = max_tokens - overlap) and
store the number on each vector-store file as the `chunks` attribute, so
totals survive between runs without any local state.

Citation anchors: the bot must cite "Article URL:" lines, but a plain
article only has that line at the top, so most chunks of a long article
(57% of all chunks in this corpus) carry no URL at all. The uploaded copy
therefore repeats the line at every H2/H3 and at least every
`ANCHOR_EVERY_TOKENS`, which leaves practically every chunk citeable.
"""

from __future__ import annotations

import math
import re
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


ANCHOR_EVERY_TOKENS = 600
_SECTION_HEADING = re.compile(r"^#{2,3} ")
_FENCE = re.compile(r"^(```|~~~)")


def _blocks(body: str) -> list[str]:
    """Split on blank lines, keeping fenced code blocks whole."""
    blocks: list[str] = []
    current: list[str] = []
    in_fence = False
    for line in body.split("\n"):
        if _FENCE.match(line):
            in_fence = not in_fence
        if not line.strip() and not in_fence:
            if current:
                blocks.append("\n".join(current))
                current = []
            continue
        current.append(line)
    if current:
        blocks.append("\n".join(current))
    return blocks


def with_citation_anchors(markdown: str, url: str, every_tokens: int = ANCHOR_EVERY_TOKENS) -> str:
    """Repeat `Article URL: <url>` before each H2/H3 and at least every `every_tokens`."""
    anchor = f"Article URL: {url}"
    header_end = markdown.find(anchor)
    if header_end < 0:
        return markdown
    header_end += len(anchor)
    out = [markdown[:header_end]]
    since_anchor = 0
    for block in _blocks(markdown[header_end:]):
        if _SECTION_HEADING.match(block) or since_anchor >= every_tokens:
            out.append(anchor)
            since_anchor = 0
        out.append(block)
        since_anchor += count_tokens(block)
    return "\n\n".join(out) + "\n"
