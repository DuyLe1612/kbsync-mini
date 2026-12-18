"""Scrape -> Markdown -> delta -> vector store, plus the run report."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .chunking import chunk_count, count_tokens, with_citation_anchors
from .converter import article_slug, content_hash, render_article
from .delta import DeltaPlan, LocalDoc, plan_delta
from .vector_store import StoreGateway
from .zendesk import Article

log = logging.getLogger(__name__)


@dataclass
class SyncReport:
    added: int = 0
    updated: int = 0
    skipped: int = 0
    deleted: int = 0
    cleaned_up: int = 0
    failed: int = 0
    files_uploaded: int = 0
    chunks_embedded: int = 0
    store_files: int | None = None
    store_chunks: int | None = None
    dry_run: bool = False
    deletions_suppressed: str | None = None
    failures: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)

    def summary_line(self) -> str:
        keys = ("added", "updated", "skipped", "deleted", "failed",
                "files_uploaded", "chunks_embedded", "store_files", "store_chunks")
        return " ".join(f"{k}={getattr(self, k)}" for k in keys)


def build_local_docs(articles: list[Article], max_tokens: int, overlap: int) -> list[LocalDoc]:
    docs = []
    for art in articles:
        md = render_article(art.title, art.html_url, art.body_html)
        upload = with_citation_anchors(md, art.html_url)
        docs.append(
            LocalDoc(
                article_id=str(art.id),
                slug=article_slug(art.id, art.html_url),
                title=art.title,
                url=art.html_url,
                updated_at=art.updated_at,
                markdown=md,
                content_hash=content_hash(upload),
                chunks=chunk_count(count_tokens(upload), max_tokens, overlap),
                upload_markdown=upload,
            )
        )
    return docs


def write_markdown(docs: list[LocalDoc], out_dir: Path, *, prune: bool) -> tuple[int, int]:
    """Mirror docs into out_dir. Returns (written, pruned). Unchanged files are not rewritten."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    keep = set()
    for doc in docs:
        path = out_dir / doc.filename
        keep.add(path.name)
        if not path.exists() or path.read_text(encoding="utf-8") != doc.markdown:
            path.write_text(doc.markdown, encoding="utf-8", newline="\n")
            written += 1
    pruned = 0
    if prune:  # articles deleted on the site disappear locally too
        for path in out_dir.glob("*.md"):
            if path.name not in keep:
                path.unlink()
                pruned += 1
    return written, pruned


def apply_plan(
    store: StoreGateway, plan: DeltaPlan, report: SyncReport, workers: int = 8
) -> tuple[dict[str, str], set[str]]:
    """Apply the plan. Returns (article_id -> new file id, removed file ids)."""
    to_upload = plan.add + plan.update
    result = store.upload(to_upload)
    report.failures.update(result.failed)
    report.failed = len(result.failed)

    uploaded = {d.article_id: d for d in to_upload if d.article_id in result.uploaded}
    report.added = sum(1 for d in plan.add if d.article_id in uploaded)
    report.updated = sum(1 for d in plan.update if d.article_id in uploaded)
    report.files_uploaded = len(uploaded)
    report.chunks_embedded = sum(d.chunks for d in uploaded.values())

    # The new copy is live; only now drop the old one. A failed update keeps
    # serving the previous version instead of leaving a hole.
    to_remove = [old.vs_file_id for old in plan.replaced if old.article_id in uploaded]
    for gone in plan.delete:
        log.info("article %s removed from help center; deleting %s", gone.article_id, gone.vs_file_id)
        to_remove.append(gone.vs_file_id)
    to_remove += [junk.vs_file_id for junk in plan.cleanup]
    report.deleted = len({d.article_id for d in plan.delete})
    report.cleaned_up = len(plan.cleanup)

    removed: set[str] = set()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(store.remove, fid): fid for fid in to_remove}
        for fut in as_completed(futures):
            fid = futures[fut]
            try:
                fut.result()
                removed.add(fid)
            except Exception as exc:  # noqa: BLE001 - the next run retries via cleanup
                report.failures[f"remove:{fid}"] = str(exc)
    report.failed = len(report.failures)
    return result.uploaded, removed


def run_sync(
    store: StoreGateway,
    docs: list[LocalDoc],
    *,
    full_scrape: bool,
    guard_ratio: float = 0.5,
    dry_run: bool = False,
) -> SyncReport:
    remote = store.list_remote()
    plan = plan_delta(docs, remote, full_scrape=full_scrape, guard_ratio=guard_ratio)
    report = SyncReport(dry_run=dry_run, skipped=len(plan.skip),
                        deletions_suppressed=plan.deletions_suppressed)
    if plan.deletions_suppressed:
        log.warning(plan.deletions_suppressed)
    log.info("plan: %s", plan.counts())

    if dry_run:
        c = plan.counts()
        report.added, report.updated, report.deleted = c["added"], c["updated"], c["deleted"]
        report.cleaned_up = c["cleaned_up"]
        for label, items in (("add", plan.add), ("update", plan.update)):
            for d in items:
                log.info("[dry-run] %s %s", label, d.filename)
        for d in plan.delete:
            log.info("[dry-run] delete article %s (%s)", d.article_id, d.vs_file_id)
        return report

    uploaded, removed = apply_plan(store, plan, report)
    for aid, err in report.failures.items():
        log.error("article %s failed: %s", aid, err)

    # Store totals = pre-run snapshot minus what we removed plus what we added.
    # (Re-listing right after deletes can still return the deleted files.)
    chunks_by_file = {r.vs_file_id: r.chunks for r in remote if r.article_id and r.status == "completed"}
    for fid in removed:
        chunks_by_file.pop(fid, None)
    doc_chunks = {d.article_id: d.chunks for d in docs}
    for aid, fid in uploaded.items():
        chunks_by_file[fid] = doc_chunks[aid]
    report.store_files = len(chunks_by_file)
    report.store_chunks = sum(chunks_by_file.values())
    return report
