"""Read published articles from the public Zendesk Help Center API."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)

USER_AGENT = "kbsync-mini/1.0 (+help-center-sync)"


@dataclass(frozen=True)
class Article:
    id: int
    title: str
    html_url: str
    body_html: str
    updated_at: str
    section_id: int | None = None


def make_session(retries: int = 5) -> requests.Session:
    """Session with retry/backoff on 429 and 5xx, honouring Retry-After."""
    retry = Retry(
        total=retries,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    return session


def iter_articles(
    base_url: str,
    locale: str = "en-us",
    session: requests.Session | None = None,
    per_page: int = 100,
    timeout: float = 30.0,
) -> Iterator[Article]:
    """Yield every published article, following `next_page` until the end.

    Drafts are skipped. Any HTTP error raises, so a partial listing never
    reaches the delta step (where it could look like mass deletion).
    """
    session = session or make_session()
    url: str | None = (
        f"{base_url}/api/v2/help_center/{locale}/articles.json"
        f"?per_page={per_page}&sort_by=created_at&sort_order=asc"
    )
    page = 0
    while url:
        page += 1
        resp = session.get(url, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
        for raw in payload.get("articles", []):
            if raw.get("draft"):
                continue
            yield Article(
                id=int(raw["id"]),
                title=(raw.get("title") or "").strip(),
                html_url=raw["html_url"],
                body_html=raw.get("body") or "",
                updated_at=raw.get("updated_at") or "",
                section_id=raw.get("section_id"),
            )
        log.debug("fetched page %s", page)
        url = payload.get("next_page")


def fetch_articles(base_url: str, locale: str = "en-us", limit: int = 0) -> list[Article]:
    articles: list[Article] = []
    for art in iter_articles(base_url, locale):
        articles.append(art)
        if limit and len(articles) >= limit:
            break
    return articles
