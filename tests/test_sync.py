"""End-to-end sync runs against an in-memory vector store."""

import itertools

from kbsync.delta import RemoteDoc
from kbsync.sync import build_local_docs, run_sync, write_markdown
from kbsync.vector_store import UploadResult
from kbsync.zendesk import Article


class FakeStore:
    def __init__(self, fail_ids: set[str] = frozenset()):
        self.files: dict[str, RemoteDoc] = {}
        self.fail_ids = set(fail_ids)
        self.log: list[tuple[str, str]] = []
        self._ids = itertools.count(1)
        self._clock = itertools.count(1)

    def list_remote(self):
        return list(self.files.values())

    def upload(self, docs):
        res = UploadResult(uploaded={}, failed={})
        for d in docs:
            if d.article_id in self.fail_ids:
                res.failed[d.article_id] = "boom"
                continue
            fid = f"file-{next(self._ids)}"
            self.files[fid] = RemoteDoc(fid, d.article_id, d.content_hash, "completed",
                                        next(self._clock), d.chunks)
            res.uploaded[d.article_id] = fid
            self.log.append(("upload", fid))
        return res

    def remove(self, file_id):
        self.files.pop(file_id, None)
        self.log.append(("remove", file_id))

    def article_ids(self):
        return sorted(f.article_id for f in self.files.values())


def art(aid: int, body: str = "<p>v1</p>") -> Article:
    return Article(id=aid, title=f"Title {aid}", html_url=f"https://s/hc/en-us/articles/{aid}-T",
                   body_html=body, updated_at="2026-01-01T00:00:00Z")


def docs(*articles):
    return build_local_docs(list(articles), max_tokens=1000, overlap=200)


def test_first_run_then_noop_run():
    store = FakeStore()
    r1 = run_sync(store, docs(art(1), art(2)), full_scrape=True)
    assert (r1.added, r1.updated, r1.skipped) == (2, 0, 0)
    assert r1.files_uploaded == 2 and r1.chunks_embedded == 2
    assert r1.store_files == 2 and r1.store_chunks == 2

    r2 = run_sync(store, docs(art(1), art(2)), full_scrape=True)
    assert (r2.added, r2.updated, r2.skipped, r2.files_uploaded) == (0, 0, 2, 0)


def test_update_uploads_new_copy_before_removing_old():
    store = FakeStore()
    run_sync(store, docs(art(1)), full_scrape=True)
    (old_id,) = store.files
    store.log.clear()

    r = run_sync(store, docs(art(1, "<p>v2</p>")), full_scrape=True)
    assert (r.added, r.updated, r.skipped) == (0, 1, 0)
    assert store.log[0][0] == "upload"
    assert store.log[1] == ("remove", old_id)
    assert store.article_ids() == ["1"]


def test_article_deleted_on_site_is_removed_from_store():
    store = FakeStore()
    run_sync(store, docs(art(1), art(2)), full_scrape=True)
    r = run_sync(store, docs(art(1)), full_scrape=True)
    assert r.deleted == 1
    assert store.article_ids() == ["1"]


def test_store_totals_do_not_trust_a_lagging_list_after_deletes():
    class LaggyStore(FakeStore):
        """Like the real API: deleted files can still be listed for a moment."""

        def __init__(self):
            super().__init__()
            self.ghosts = {}

        def list_remote(self):
            return list({**self.ghosts, **self.files}.values())

        def remove(self, file_id):
            self.ghosts[file_id] = self.files.get(file_id)
            super().remove(file_id)

    store = LaggyStore()
    run_sync(store, docs(art(1), art(2), art(3)), full_scrape=True)
    store.ghosts.clear()
    r = run_sync(store, docs(art(1, "<p>v2</p>"), art(2)), full_scrape=True)
    assert (r.updated, r.skipped, r.deleted) == (1, 1, 1)
    assert (r.store_files, r.store_chunks) == (2, 2)


def test_failed_update_keeps_serving_previous_version():
    store = FakeStore()
    run_sync(store, docs(art(1)), full_scrape=True)
    store.fail_ids = {"1"}
    r = run_sync(store, docs(art(1, "<p>v2</p>")), full_scrape=True)
    assert r.failed == 1 and r.updated == 0
    assert store.article_ids() == ["1"]  # old copy still there


def test_dry_run_changes_nothing():
    store = FakeStore()
    r = run_sync(store, docs(art(1)), full_scrape=True, dry_run=True)
    assert r.added == 1 and r.dry_run
    assert store.files == {}


def test_write_markdown_mirrors_and_prunes(tmp_path):
    write_markdown(docs(art(1), art(2)), tmp_path, prune=True)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["1-T.md", "2-T.md"]
    written, pruned = write_markdown(docs(art(1)), tmp_path, prune=True)
    assert (written, pruned) == (0, 1)
    assert [p.name for p in tmp_path.iterdir()] == ["1-T.md"]


def test_failed_removal_is_reported_and_retried_next_run():
    class FlakyRemove(FakeStore):
        broken = True

        def remove(self, file_id):
            if self.broken:
                raise RuntimeError("503")
            super().remove(file_id)

    store = FlakyRemove()
    run_sync(store, docs(art(1)), full_scrape=True)
    r = run_sync(store, docs(art(1, "<p>v2</p>")), full_scrape=True)
    assert r.updated == 1 and r.failed == 1  # new copy live, old copy left behind
    store.broken = False
    r = run_sync(store, docs(art(1, "<p>v2</p>")), full_scrape=True)
    assert (r.skipped, r.cleaned_up, r.failed) == (1, 1, 0)
    assert store.article_ids() == ["1"]
