"""Daily job: re-scrape the help center and push only the delta to the vector store.

    python main.py                 # full run (needs OPENAI_API_KEY or API_KEY)
    python main.py --dry-run       # show the delta, change nothing
    python main.py --scrape-only   # scrape + convert to data/articles, no OpenAI

Exit code 0 on success, 1 on any failure (so cron/CI marks the run red).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import UTC, datetime

from kbsync.chunking import static_strategy
from kbsync.config import load_settings
from kbsync.sync import SyncReport, build_local_docs, run_sync, write_markdown
from kbsync.zendesk import fetch_articles

log = logging.getLogger("kbsync")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dry-run", action="store_true", help="show the delta; never write to the store")
    p.add_argument("--scrape-only", action="store_true", help="scrape + convert only; no OpenAI calls")
    p.add_argument("--max-articles", type=int, default=None, help="limit articles (disables deletions)")
    return p.parse_args(argv)


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
        stream=sys.stdout,
    )
    logging.Formatter.converter = time.gmtime
    for noisy in ("httpx", "httpx2", "openai", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging()
    s = load_settings()
    limit = args.max_articles if args.max_articles is not None else s.max_articles
    started = time.monotonic()

    if not args.scrape_only and not s.openai_api_key:
        log.error("OPENAI_API_KEY (or API_KEY) is not set; use --scrape-only to run without it")
        return 1

    try:
        articles = fetch_articles(s.help_center_url, s.locale, limit=limit)
        log.info("scraped %d articles from %s", len(articles), s.help_center_url)
        docs = build_local_docs(articles, s.chunk_max_tokens, s.chunk_overlap_tokens)
        written, pruned = write_markdown(docs, s.articles_dir, prune=not limit)
        log.info("markdown: %d written/changed, %d pruned -> %s", written, pruned, s.articles_dir)

        if args.scrape_only:
            log.info("scrape-only: done in %.1fs", time.monotonic() - started)
            return 0

        from openai import OpenAI

        from kbsync.vector_store import EmptyStore, OpenAIVectorStore, resolve_vector_store

        client = OpenAI(api_key=s.openai_api_key, max_retries=5)
        vs_id = resolve_vector_store(client, s.vector_store_id, s.vector_store_name,
                                     create=not args.dry_run)
        if vs_id is None:
            log.info("vector store %r does not exist yet; dry run treats it as empty", s.vector_store_name)
            store = EmptyStore()
        else:
            log.info("vector store %s; chunking static max=%d overlap=%d",
                     vs_id, s.chunk_max_tokens, s.chunk_overlap_tokens)
            store = OpenAIVectorStore(
                client, vs_id, static_strategy(s.chunk_max_tokens, s.chunk_overlap_tokens), s.upload_workers
            )
        report = run_sync(store, docs, full_scrape=not limit,
                          guard_ratio=s.delete_guard_ratio, dry_run=args.dry_run)
    except Exception:
        log.exception("sync failed")
        return 1

    elapsed = time.monotonic() - started
    log.info("SUMMARY %s duration=%.1fs", report.summary_line(), elapsed)
    write_report(s.artifacts_dir, report, vs_id, len(articles), elapsed)
    return 1 if report.failed else 0


def write_report(out_dir, report: SyncReport, vs_id: str, scraped: int, elapsed: float) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "vector_store_id": vs_id,
        "articles_scraped": scraped,
        "duration_seconds": round(elapsed, 1),
        **report.as_dict(),
    }
    (out_dir / "last_run.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
