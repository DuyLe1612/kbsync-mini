"""Thin gateway over the OpenAI Files + Vector Stores API.

`sync.py` depends only on the `StoreGateway` protocol, so tests run against
an in-memory fake and this module is the single place that talks to OpenAI.
"""

from __future__ import annotations

import io
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Protocol

from openai import NotFoundError, OpenAI

from .delta import LocalDoc, RemoteDoc

log = logging.getLogger(__name__)

MANAGED_BY = "kbsync"


@dataclass
class UploadResult:
    uploaded: dict[str, str]  # article_id -> file id now live in the store
    failed: dict[str, str]  # article_id -> error message


class StoreGateway(Protocol):
    def list_remote(self) -> list[RemoteDoc]: ...
    def upload(self, docs: list[LocalDoc]) -> UploadResult: ...
    def remove(self, file_id: str) -> None: ...


def doc_attributes(doc: LocalDoc) -> dict[str, str | float | bool]:
    """State carried on each vector-store file (max 16 keys, values <= 512 chars)."""
    return {
        "article_id": doc.article_id,
        "content_hash": doc.content_hash,
        "source_updated_at": doc.updated_at,
        "url": doc.url[:512],
        "title": doc.title[:512],
        "chunks": doc.chunks,
        "managed_by": MANAGED_BY,
    }


def resolve_vector_store(
    client: OpenAI, vector_store_id: str | None, name: str, *, create: bool = True
) -> str | None:
    """Use VECTOR_STORE_ID if given, else find by name, else create it (unless create=False)."""
    if vector_store_id:
        return client.vector_stores.retrieve(vector_store_id).id
    matches = [vs for vs in client.vector_stores.list(limit=100) if vs.name == name]
    if matches:
        matches.sort(key=lambda vs: vs.created_at, reverse=True)
        if len(matches) > 1:
            log.warning("%d vector stores named %r; using newest %s", len(matches), name, matches[0].id)
        return matches[0].id
    if not create:
        return None
    vs = client.vector_stores.create(name=name, metadata={"managed_by": MANAGED_BY})
    log.info("created vector store %s (%s)", vs.id, name)
    return vs.id


class EmptyStore:
    """Stand-in for a vector store that does not exist yet (dry runs only)."""

    def list_remote(self) -> list[RemoteDoc]:
        return []

    def upload(self, docs: list[LocalDoc]) -> UploadResult:
        raise RuntimeError("EmptyStore is read-only")

    def remove(self, file_id: str) -> None:
        raise RuntimeError("EmptyStore is read-only")


class OpenAIVectorStore:
    def __init__(self, client: OpenAI, vector_store_id: str, chunking_strategy: dict, workers: int = 8):
        self.client = client
        self.vector_store_id = vector_store_id
        self.chunking_strategy = chunking_strategy
        self.workers = workers

    def list_remote(self) -> list[RemoteDoc]:
        out: list[RemoteDoc] = []
        for f in self.client.vector_stores.files.list(self.vector_store_id, limit=100):
            attrs = f.attributes or {}
            ours = attrs.get("managed_by") == MANAGED_BY
            out.append(
                RemoteDoc(
                    vs_file_id=f.id,
                    article_id=str(attrs["article_id"]) if ours and "article_id" in attrs else None,
                    content_hash=str(attrs.get("content_hash")) if ours else None,
                    status=f.status,
                    created_at=f.created_at,
                    chunks=int(attrs.get("chunks", 0) or 0) if ours else 0,
                )
            )
        return out

    def _create_file(self, doc: LocalDoc) -> str:
        buf = io.BytesIO(doc.upload_text.encode("utf-8"))
        return self.client.files.create(file=(doc.filename, buf, "text/markdown"), purpose="assistants").id

    def upload(self, docs: list[LocalDoc]) -> UploadResult:
        result = UploadResult(uploaded={}, failed={})
        if not docs:
            return result

        # 1) Upload raw files in parallel (one HTTP request each).
        file_ids: dict[str, str] = {}
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            futures = {pool.submit(self._create_file, d): d for d in docs}
            for fut, doc in futures.items():
                try:
                    file_ids[doc.article_id] = fut.result()
                except Exception as exc:  # noqa: BLE001 - record and continue
                    result.failed[doc.article_id] = f"file upload: {exc}"
        if not file_ids:
            return result

        # 2) Attach them in one batch, each with its own attributes, then wait
        #    until OpenAI has chunked + embedded everything.
        by_id = {d.article_id: d for d in docs}
        batch = self.client.vector_stores.file_batches.create_and_poll(
            vector_store_id=self.vector_store_id,
            poll_interval_ms=5000,
            files=[
                {
                    "file_id": fid,
                    "attributes": doc_attributes(by_id[aid]),
                    "chunking_strategy": self.chunking_strategy,
                }
                for aid, fid in file_ids.items()
            ],
        )
        log.info("batch %s: %s", batch.id, batch.file_counts.model_dump())

        failed_ids: dict[str, str] = {}
        if batch.file_counts.completed != len(file_ids):
            for f in self.client.vector_stores.file_batches.list_files(
                batch_id=batch.id, vector_store_id=self.vector_store_id, limit=100
            ):
                if f.status != "completed":
                    failed_ids[f.id] = f.last_error.message if f.last_error else f.status

        for aid, fid in file_ids.items():
            if fid in failed_ids:
                result.failed[aid] = f"embedding: {failed_ids[fid]}"
                self.remove(fid)
            else:
                result.uploaded[aid] = fid
        return result

    def remove(self, file_id: str) -> None:
        """Detach from the vector store and delete the stored File (no orphans)."""
        for call in (
            lambda: self.client.vector_stores.files.delete(file_id, vector_store_id=self.vector_store_id),
            lambda: self.client.files.delete(file_id),
        ):
            try:
                call()
            except NotFoundError:
                pass
