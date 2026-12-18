from kbsync.delta import LocalDoc, RemoteDoc, plan_delta


def local(aid: str, h: str = "h1") -> LocalDoc:
    return LocalDoc(article_id=aid, slug=f"{aid}-x", title="t", url=f"https://x/{aid}",
                    updated_at="2026-01-01T00:00:00Z", markdown="m", content_hash=h, chunks=1)


def remote(aid: str | None, h: str = "h1", status: str = "completed", fid: str | None = None,
           created_at: int = 1) -> RemoteDoc:
    return RemoteDoc(vs_file_id=fid or f"file-{aid}-{h}-{created_at}", article_id=aid,
                     content_hash=h, status=status, created_at=created_at, chunks=1)


def ids(docs) -> list[str]:
    return sorted(d.article_id for d in docs)


def test_first_run_adds_everything():
    plan = plan_delta([local("1"), local("2")], [])
    assert ids(plan.add) == ["1", "2"]
    assert plan.counts() == {"added": 2, "updated": 0, "skipped": 0, "deleted": 0, "cleaned_up": 0}


def test_unchanged_hash_is_skipped():
    plan = plan_delta([local("1", "h1")], [remote("1", "h1")])
    assert ids(plan.skip) == ["1"]
    assert not plan.add and not plan.update


def test_changed_hash_is_update_and_old_copy_replaced():
    old = remote("1", "old")
    plan = plan_delta([local("1", "new")], [old])
    assert ids(plan.update) == ["1"]
    assert plan.replaced == [old]
    assert not plan.delete


def test_article_removed_from_site_is_deleted():
    gone = remote("2")
    plan = plan_delta([local("1")], [remote("1"), gone])
    assert plan.delete == [gone]
    assert plan.deletions_suppressed is None


def test_partial_scrape_never_deletes():
    plan = plan_delta([local("1")], [remote("1"), remote("2")], full_scrape=False)
    assert plan.delete == []
    assert "partial scrape" in plan.deletions_suppressed


def test_suspiciously_small_scrape_trips_guard():
    remotes = [remote(str(i)) for i in range(10)]
    plan = plan_delta([local("0"), local("1")], remotes, guard_ratio=0.5)
    assert plan.delete == []
    assert "guard" in plan.deletions_suppressed


def test_scrape_at_guard_threshold_still_deletes():
    remotes = [remote(str(i)) for i in range(4)]
    plan = plan_delta([local("0"), local("1")], remotes, guard_ratio=0.5)
    assert ids(plan.delete) == ["2", "3"]


def test_failed_remote_file_is_cleaned_and_article_reuploaded():
    failed = remote("1", status="failed")
    plan = plan_delta([local("1")], [failed])
    assert plan.cleanup == [failed]
    assert ids(plan.add) == ["1"]


def test_duplicate_copies_from_interrupted_run_are_cleaned():
    keep = remote("1", "h1", created_at=5)
    stale = remote("1", "old", created_at=1)
    plan = plan_delta([local("1", "h1")], [stale, keep])
    assert ids(plan.skip) == ["1"]
    assert plan.cleanup == [stale]


def test_in_progress_copy_with_same_hash_is_not_trusted():
    pending = remote("1", "h1", status="in_progress")
    plan = plan_delta([local("1", "h1")], [pending])
    assert ids(plan.update) == ["1"]
    assert plan.replaced == [pending]


def test_files_we_do_not_manage_are_left_alone():
    foreign = remote(None, h="", fid="file-manual")
    plan = plan_delta([local("1")], [foreign])
    assert foreign not in plan.delete + plan.cleanup + plan.replaced
