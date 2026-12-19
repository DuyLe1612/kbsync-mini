"""Log publishing against an in-memory fake of the GitHub Git Data API."""

import base64
import hashlib
import itertools

import pytest

from kbsync.joblogs import GitHubLogSink, RunRecord, append_history, render_readme, summary_from_log


class FakeResponse:
    def __init__(self, status: int, body: dict | None = None):
        self.status_code, self._body, self.text = status, body or {}, str(body)

    def json(self):
        return self._body


class FakeGitHub:
    """Just enough of /git/{ref,commits,trees,blobs,refs} to hold one branch."""

    def __init__(self):
        self.headers: dict[str, str] = {}
        self.blobs: dict[str, str] = {}
        self.trees: dict[str, dict[str, str]] = {}  # tree sha -> {path: blob sha}
        self.commits: dict[str, dict] = {}
        self.refs: dict[str, str] = {}
        self.move_ref_once = False  # simulate another writer winning the race
        self._n = itertools.count(1)

    def files(self, branch="job-logs") -> dict[str, str]:
        tree = self.trees[self.commits[self.refs[branch]]["tree"]]
        return {p: self.blobs[s] for p, s in tree.items()}

    def _blob(self, text: str) -> str:
        sha = hashlib.sha1(text.encode()).hexdigest()
        self.blobs[sha] = text
        return sha

    def request(self, method, url, json=None, params=None, timeout=None):
        path = url.split("/repos/o/r", 1)[1]
        if method == "GET" and path.startswith("/git/ref/heads/"):
            sha = self.refs.get(path.rsplit("/", 1)[1])
            return FakeResponse(200, {"object": {"sha": sha}}) if sha else FakeResponse(404)
        if method == "GET" and path.startswith("/git/commits/"):
            return FakeResponse(200, {"tree": {"sha": self.commits[path.rsplit("/", 1)[1]]["tree"]}})
        if method == "GET" and path.startswith("/git/trees/"):
            tree = self.trees[path.rsplit("/", 1)[1]]
            entries = [{"path": p, "sha": s, "type": "blob"} for p, s in tree.items()]
            return FakeResponse(200, {"tree": entries})
        if method == "GET" and path.startswith("/git/blobs/"):
            text = self.blobs[path.rsplit("/", 1)[1]]
            return FakeResponse(200, {"content": base64.b64encode(text.encode()).decode()})
        if method == "POST" and path == "/git/trees":
            tree = dict(self.trees[json["base_tree"]]) if "base_tree" in json else {}
            for e in json["tree"]:
                if "content" in e:
                    tree[e["path"]] = self._blob(e["content"])
                elif e["sha"] is None:
                    tree.pop(e["path"])
            sha = f"tree{next(self._n)}"
            self.trees[sha] = tree
            return FakeResponse(201, {"sha": sha})
        if method == "POST" and path == "/git/commits":
            sha = f"commit{next(self._n)}"
            self.commits[sha] = {"tree": json["tree"], "parents": json["parents"], "message": json["message"]}
            return FakeResponse(201, {"sha": sha})
        if method == "POST" and path == "/git/refs":
            self.refs[json["ref"].removeprefix("refs/heads/")] = json["sha"]
            return FakeResponse(201)
        if method == "PATCH" and path.startswith("/git/refs/heads/"):
            branch = path.rsplit("/", 1)[1]
            if self.move_ref_once:
                self.move_ref_once = False
                self._advance(branch)
            if self.refs[branch] not in self.commits[json["sha"]]["parents"]:
                return FakeResponse(422, {"message": "Update is not a fast forward"})
            self.refs[branch] = json["sha"]
            return FakeResponse(200)
        raise AssertionError(f"unexpected {method} {path}")

    def _advance(self, branch):
        head = self.refs[branch]
        sha = f"commit{next(self._n)}"
        self.commits[sha] = {"tree": self.commits[head]["tree"], "parents": [head], "message": "other"}
        self.refs[branch] = sha


def rec(stamp, outcome="success", summary="added=0 skipped=3", ran_on="DigitalOcean App Platform"):
    return RunRecord(stamp, outcome, summary, ran_on)


def sink(gh, keep=90):
    return GitHubLogSink("tkn", "o/r", keep=keep, session=gh)


def test_summary_from_log():
    text = "x INFO kbsync: scraped 3\n2026 INFO kbsync: SUMMARY added=1 skipped=2 duration=1.0s\n"
    assert summary_from_log(text) == "added=1 skipped=2 duration=1.0s"
    assert summary_from_log("ERROR boom\n") == "n/a"


def test_history_keeps_last_n_and_reports_dropped():
    h = ""
    for i in range(4):
        h, dropped = append_history(h, rec(f"s{i}"), keep=3)
    assert [r.split("\t")[0] for r in h.splitlines()] == ["s1", "s2", "s3"]
    assert dropped == ["s0"]


def test_readme_newest_first_and_links_run_urls():
    h, _ = append_history("", rec("s1", ran_on="https://github.com/o/r/actions/runs/1"), keep=9)
    h, _ = append_history(h, rec("s2", outcome="failure", summary="n/a"), keep=9)
    lines = render_readme(h).splitlines()
    assert "s2 | failure | `n/a`" in lines[6] and "DigitalOcean App Platform" in lines[6]
    assert "[GitHub Actions](https://github.com/o/r/actions/runs/1)" in lines[7]


def test_publish_creates_branch_then_appends_in_one_commit_each():
    gh = FakeGitHub()
    sink(gh).publish(rec("s1"), "log one\n", '{"added": 0}')
    sink(gh).publish(rec("s2", outcome="failure"), "log two\n", None)  # failed run: no report

    files = gh.files()
    assert files["latest.log"] == "log two\n" and files["runs/s1.log"] == "log one\n"
    assert files["latest.json"] == '{"added": 0}'  # last good report stays
    assert "runs/s2.json" not in files
    assert [r.split("\t")[1] for r in files["history.tsv"].splitlines()] == ["success", "failure"]
    head = gh.commits[gh.refs["job-logs"]]
    assert head["message"] == "logs: run s2 (failure)" and len(head["parents"]) == 1


def test_publish_prunes_runs_beyond_keep():
    gh = FakeGitHub()
    for i in range(3):
        sink(gh, keep=2).publish(rec(f"s{i}"), f"log {i}\n", "{}")
    files = gh.files()
    assert "runs/s0.log" not in files and "runs/s0.json" not in files
    assert {"runs/s1.log", "runs/s2.log"} <= files.keys()
    assert len(files["history.tsv"].splitlines()) == 2


def test_publish_retries_when_branch_moves():
    gh = FakeGitHub()
    sink(gh).publish(rec("s1"), "a\n", "{}")
    gh.move_ref_once = True
    sink(gh).publish(rec("s2"), "b\n", "{}")
    assert gh.files()["latest.log"] == "b\n"
    head = gh.commits[gh.refs["job-logs"]]
    assert gh.commits[head["parents"][0]]["message"] == "other"  # rebased on the other writer


def test_publish_raises_on_api_error():
    gh = FakeGitHub()
    gh.request = lambda *a, **k: FakeResponse(401, {"message": "Bad credentials"})
    with pytest.raises(RuntimeError, match="401"):
        sink(gh).publish(rec("s1"), "a\n", "{}")
