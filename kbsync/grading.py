"""Deterministic checks used by the eval (pure functions, unit-tested)."""

from __future__ import annotations

import re

_ARTICLE_URL = re.compile(r"Article URL:\s*<?(https?://[^\s>)\]]+)", re.I)
_LIST_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+\S", re.M)
_ARTICLE_ID = re.compile(r"/articles/(\d+)")


def cited_urls(answer: str) -> list[str]:
    """URLs on `Article URL:` lines, in order, without trailing punctuation."""
    return [u.rstrip(".,;") for u in _ARTICLE_URL.findall(answer)]


def article_id(url: str) -> str | None:
    m = _ARTICLE_ID.search(url)
    return m.group(1) if m else None


def list_items(answer: str) -> int:
    """Bullet or numbered list items, excluding the `Article URL:` lines themselves."""
    body = _ARTICLE_URL.sub("", answer)
    return len(_LIST_ITEM.findall(body))


def check_in_scope(answer: str, expected_ids: list[str], known_ids: set[str]) -> dict[str, bool]:
    urls = cited_urls(answer)
    ids = [article_id(u) for u in urls]
    return {
        "has_citation": bool(urls),
        "max_3_citations": len(urls) <= 3,
        "max_5_bullets": list_items(answer) <= 5,
        "citations_exist": all(i in known_ids for i in ids) if ids else False,
        "expected_article_cited": any(i in expected_ids for i in ids) if expected_ids else True,
    }
