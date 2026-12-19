"""Publish a run's log to the public `job-logs` branch through the GitHub API.

The job runs on a container host (DigitalOcean App Platform) whose own logs
need a login, so each run commits its log here, where anyone can read it at a
plain GitHub URL. Everything goes into one commit made with the Git Data API,
so the image needs no git binary and no checkout:

    runs/<stamp>.log, runs/<stamp>.json   this run
    latest.log, latest.json               copies of the newest run
    history.tsv                           one line per run (last KEEP runs)
    README.md                             the same history as a table

Publishing is optional: with no token configured it is skipped, so local runs
and tests never touch GitHub.
"""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass

import requests

log = logging.getLogger(__name__)

API = "https://api.github.com"


@dataclass(frozen=True)
class RunRecord:
    stamp: str  # e.g. 2026-12-19T03-23-05Z, also the file name under runs/
    outcome: str  # success | failure
    summary: str  # the SUMMARY counts, or "n/a"
    ran_on: str  # a run URL, or a label such as "DigitalOcean App Platform"


def summary_from_log(log_text: str) -> str:
    lines = [ln for ln in log_text.splitlines() if " SUMMARY " in ln]
    return lines[-1].split(" SUMMARY ", 1)[1].strip() if lines else "n/a"


def append_history(history: str, rec: RunRecord, keep: int) -> tuple[str, list[str]]:
    """Add a run to history.tsv. Returns the new text and the stamps that fell off the end."""
    rows = [r for r in history.splitlines() if r.strip()]
    rows.append("\t".join((rec.stamp, rec.outcome, rec.summary, rec.ran_on)))
    dropped = [r.split("\t", 1)[0] for r in rows[:-keep]] if len(rows) > keep else []
    return "\n".join(rows[-keep:]) + "\n", dropped


def render_readme(history: str) -> str:
    out = [
        "# Daily sync job logs",
        "",
        "Latest: [latest.log](latest.log) · [latest.json](latest.json)",
        "",
        "| Run (UTC) | Result | Counts | Log | Ran on |",
        "|---|---|---|---|---|",
    ]
    for row in reversed([r for r in history.splitlines() if r.strip()]):
        stamp, outcome, summary, ran_on = (row.split("\t") + ["", "", ""])[:4]
        where = f"[GitHub Actions]({ran_on})" if ran_on.startswith("http") else ran_on
        out.append(f"| {stamp} | {outcome} | `{summary}` | [log](runs/{stamp}.log) | {where} |")
    return "\n".join(out) + "\n"


class GitHubLogSink:
    def __init__(self, token: str, repo: str, branch: str = "job-logs", keep: int = 90,
                 session: requests.Session | None = None):
        self.repo, self.branch, self.keep = repo, branch, keep
        self.http = session or requests.Session()
        self.http.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })

    def _call(self, method: str, path: str, **kw) -> requests.Response:
        r = self.http.request(method, f"{API}/repos/{self.repo}{path}", timeout=30, **kw)
        if r.status_code >= 400 and not (method == "GET" and r.status_code == 404):
            raise RuntimeError(f"GitHub {method} {path} -> {r.status_code}: {r.text[:200]}")
        return r

    def publish(self, rec: RunRecord, log_text: str, report_json: str | None) -> str:
        """Commit this run to the branch; returns the new commit sha. Retries a lost race once."""
        for attempt in (1, 2):
            try:
                return self._publish_once(rec, log_text, report_json)
            except _RefMoved:
                if attempt == 2:
                    raise
                log.info("job-logs branch moved during publish; retrying")
        raise AssertionError("unreachable")

    def _publish_once(self, rec: RunRecord, log_text: str, report_json: str | None) -> str:
        ref = self._call("GET", f"/git/ref/heads/{self.branch}")
        parent = ref.json()["object"]["sha"] if ref.status_code == 200 else None

        paths: dict[str, str] = {}  # path -> blob sha in the current tree
        if parent:
            tree_sha = self._call("GET", f"/git/commits/{parent}").json()["tree"]["sha"]
            tree = self._call("GET", f"/git/trees/{tree_sha}", params={"recursive": "1"}).json()
            paths = {e["path"]: e["sha"] for e in tree["tree"] if e["type"] == "blob"}

        history = ""
        if "history.tsv" in paths:
            blob = self._call("GET", f"/git/blobs/{paths['history.tsv']}").json()
            history = base64.b64decode(blob["content"]).decode("utf-8")
        history, dropped = append_history(history, rec, self.keep)

        files = {
            f"runs/{rec.stamp}.log": log_text,
            "latest.log": log_text,
            "history.tsv": history,
            "README.md": render_readme(history),
        }
        if report_json is not None:
            files[f"runs/{rec.stamp}.json"] = report_json
            files["latest.json"] = report_json
        entries = [{"path": p, "mode": "100644", "type": "blob", "content": c} for p, c in files.items()]
        for stamp in dropped:
            for ext in ("log", "json"):
                if f"runs/{stamp}.{ext}" in paths:
                    entries.append({"path": f"runs/{stamp}.{ext}", "mode": "100644", "type": "blob",
                                    "sha": None})

        body = {"tree": entries}
        if parent:
            body["base_tree"] = tree_sha
        new_tree = self._call("POST", "/git/trees", json=body).json()["sha"]
        commit = self._call("POST", "/git/commits", json={
            "message": f"logs: run {rec.stamp} ({rec.outcome})",
            "tree": new_tree,
            "parents": [parent] if parent else [],
        }).json()["sha"]

        if parent:
            r = self.http.request("PATCH", f"{API}/repos/{self.repo}/git/refs/heads/{self.branch}",
                                  json={"sha": commit, "force": False}, timeout=30)
            if r.status_code == 422:  # someone else pushed first: not a fast-forward
                raise _RefMoved
            if r.status_code >= 400:
                raise RuntimeError(f"GitHub PATCH ref -> {r.status_code}: {r.text[:200]}")
        else:
            self._call("POST", "/git/refs", json={"ref": f"refs/heads/{self.branch}", "sha": commit})
        return commit


class _RefMoved(Exception):
    pass
