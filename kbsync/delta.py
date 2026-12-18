"""Pure diff between the freshly scraped articles and what the vector store holds.

No I/O here, so every decision (add / update / skip / delete, the deletion
guard, duplicate clean-up) is unit-tested without touching any API.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field


@dataclass(frozen=True)
class LocalDoc:
    article_id: str
    slug: str
    title: str
    url: str
    updated_at: str
    markdown: str  # clean copy, saved to data/articles
    content_hash: str  # sha256 of upload_text
    chunks: int
    upload_markdown: str = ""  # copy sent to the vector store (with citation anchors)

    @property
    def filename(self) -> str:
        return f"{self.slug}.md"

    @property
    def upload_text(self) -> str:
        return self.upload_markdown or self.markdown


@dataclass(frozen=True)
class RemoteDoc:
    """One file attached to the vector store, rebuilt from its attributes."""

    vs_file_id: str  # equals the underlying File id in OpenAI
    article_id: str | None
    content_hash: str | None
    status: str
    created_at: int = 0
    chunks: int = 0


@dataclass
class DeltaPlan:
    add: list[LocalDoc] = field(default_factory=list)
    update: list[LocalDoc] = field(default_factory=list)
    skip: list[LocalDoc] = field(default_factory=list)
    # Files replaced by `update`; removed only after the new copy is live.
    replaced: list[RemoteDoc] = field(default_factory=list)
    # Articles that disappeared from the help center.
    delete: list[RemoteDoc] = field(default_factory=list)
    # Failed uploads and duplicate copies left behind by an interrupted run.
    cleanup: list[RemoteDoc] = field(default_factory=list)
    deletions_suppressed: str | None = None

    def counts(self) -> dict[str, int]:
        return {
            "added": len(self.add),
            "updated": len(self.update),
            "skipped": len(self.skip),
            "deleted": len(self.delete),
            "cleaned_up": len(self.cleanup),
        }


def plan_delta(
    local: list[LocalDoc],
    remote: list[RemoteDoc],
    *,
    full_scrape: bool = True,
    guard_ratio: float = 0.5,
) -> DeltaPlan:
    """Decide what to upload and what to remove.

    * same hash on a completed remote copy  -> skip
    * different hash                         -> update (upload new, then drop old)
    * not in the store                       -> add
    * in the store, gone from the site       -> delete (only on a full scrape,
      and only if the scrape is not suspiciously small; see `guard_ratio`)
    * failed files and duplicate copies      -> cleanup
    """
    plan = DeltaPlan()

    by_article: dict[str, list[RemoteDoc]] = defaultdict(list)
    for doc in remote:
        if doc.article_id is None:
            continue  # not ours (no attributes): never touch it
        if doc.status in ("failed", "cancelled"):
            plan.cleanup.append(doc)
            continue
        by_article[doc.article_id].append(doc)

    for doc in local:
        copies = sorted(by_article.get(doc.article_id, []), key=lambda d: d.created_at, reverse=True)
        current = next(
            (c for c in copies if c.content_hash == doc.content_hash and c.status == "completed"),
            None,
        )
        if current:
            plan.skip.append(doc)
            plan.cleanup.extend(c for c in copies if c is not current)
        elif copies:
            plan.update.append(doc)
            plan.replaced.extend(copies)
        else:
            plan.add.append(doc)

    local_ids = {d.article_id for d in local}
    gone = [d for aid, docs in by_article.items() if aid not in local_ids for d in docs]
    remote_articles = len(by_article)

    if not gone:
        return plan
    if not full_scrape:
        plan.deletions_suppressed = "partial scrape (MAX_ARTICLES set): deletions skipped"
    elif remote_articles and len(local_ids) < guard_ratio * remote_articles:
        plan.deletions_suppressed = (
            f"scraped {len(local_ids)} articles but the store holds {remote_articles}; "
            f"below the {guard_ratio:.0%} guard, deletions skipped"
        )
    else:
        plan.delete.extend(gone)
    return plan
