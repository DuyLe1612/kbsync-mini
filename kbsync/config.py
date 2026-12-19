"""Runtime settings, read once from the environment (and an optional .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_HELP_CENTER = "https://support.optisigns.com"


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    return int(raw) if raw else default


@dataclass(frozen=True)
class Settings:
    openai_api_key: str | None
    help_center_url: str
    locale: str
    vector_store_id: str | None
    vector_store_name: str
    model: str
    data_dir: Path
    artifacts_dir: Path
    max_articles: int  # 0 = all articles
    chunk_max_tokens: int
    chunk_overlap_tokens: int
    upload_workers: int
    delete_guard_ratio: float
    # Optional: publish each run's log to a public branch (see kbsync/joblogs.py).
    log_github_token: str | None
    log_github_repo: str | None
    log_branch: str
    log_keep: int
    log_ran_on: str  # a run URL or a host label, shown in the log history

    @property
    def articles_dir(self) -> Path:
        return self.data_dir / "articles"


def load_settings() -> Settings:
    load_dotenv(override=False)
    return Settings(
        # The task's sample command uses API_KEY; OPENAI_API_KEY is the SDK convention.
        openai_api_key=os.getenv("OPENAI_API_KEY") or os.getenv("API_KEY") or None,
        help_center_url=os.getenv("HELP_CENTER_URL", DEFAULT_HELP_CENTER).rstrip("/"),
        locale=os.getenv("HELP_CENTER_LOCALE", "en-us"),
        vector_store_id=os.getenv("VECTOR_STORE_ID") or None,
        vector_store_name=os.getenv("VECTOR_STORE_NAME", "optibot-kb"),
        model=os.getenv("OPENAI_MODEL", "gpt-5.5"),
        data_dir=Path(os.getenv("DATA_DIR", "data")),
        artifacts_dir=Path(os.getenv("ARTIFACTS_DIR", "artifacts")),
        max_articles=_int("MAX_ARTICLES", 0),
        chunk_max_tokens=_int("CHUNK_MAX_TOKENS", 1000),
        chunk_overlap_tokens=_int("CHUNK_OVERLAP_TOKENS", 200),
        upload_workers=_int("UPLOAD_WORKERS", 8),
        delete_guard_ratio=float(os.getenv("DELETE_GUARD_RATIO", "0.5")),
        log_github_token=os.getenv("LOG_GITHUB_TOKEN") or None,
        log_github_repo=os.getenv("LOG_GITHUB_REPO") or None,
        log_branch=os.getenv("LOG_BRANCH", "job-logs"),
        log_keep=_int("LOG_KEEP", 90),
        log_ran_on=os.getenv("LOG_RUN_URL") or os.getenv("LOG_RAN_ON", "local"),
    )
