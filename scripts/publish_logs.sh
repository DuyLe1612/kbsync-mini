#!/usr/bin/env bash
# Commit this run's log + JSON report to the `job-logs` branch so they can be
# read at a plain GitHub URL without signing in. Keeps the last 90 runs.
set -euo pipefail

BRANCH=job-logs
KEEP=90
STAMP=$(date -u +%Y-%m-%dT%H-%M-%SZ)
RUN_URL="${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}/actions/runs/${GITHUB_RUN_ID}"
OUTCOME="${RUN_OUTCOME:-unknown}"
SRC="$PWD/artifacts"
WORK=$(mktemp -d)

git config --global user.name "github-actions[bot]"
git config --global user.email "41898282+github-actions[bot]@users.noreply.github.com"

if git ls-remote --exit-code --heads origin "$BRANCH" >/dev/null 2>&1; then
  git fetch --depth=1 origin "$BRANCH"
  git worktree add -B "$BRANCH" "$WORK" FETCH_HEAD
else
  git worktree add --detach "$WORK"
  git -C "$WORK" checkout --orphan "$BRANCH"
  git -C "$WORK" rm -rfq .
fi

cd "$WORK"
mkdir -p runs
[ -f "$SRC/run.log" ] && cp "$SRC/run.log" "runs/$STAMP.log" && cp "$SRC/run.log" latest.log
[ -f "$SRC/last_run.json" ] && cp "$SRC/last_run.json" "runs/$STAMP.json" && cp "$SRC/last_run.json" latest.json

SUMMARY=$(grep -h "SUMMARY" "$SRC/run.log" 2>/dev/null | sed 's/.*SUMMARY //' | tail -1 || true)
printf '%s\t%s\t%s\t%s\n' "$STAMP" "$OUTCOME" "${SUMMARY:-n/a}" "$RUN_URL" >> history.tsv

# Retention: drop the oldest runs beyond $KEEP.
ls runs/*.log 2>/dev/null | sort | head -n -"$KEEP" | while read -r old; do
  rm -f "$old" "${old%.log}.json"
done
tail -n "$KEEP" history.tsv > history.tmp && mv history.tmp history.tsv

{
  echo "# Daily sync job logs"
  echo
  echo "Latest: [latest.log](latest.log) · [latest.json](latest.json)"
  echo
  echo "| Run (UTC) | Result | Counts | Log | Actions run |"
  echo "|---|---|---|---|---|"
  tac history.tsv | while IFS=$'\t' read -r stamp outcome summary url; do
    echo "| $stamp | $outcome | \`$summary\` | [log](runs/$stamp.log) | [run]($url) |"
  done
} > README.md

git add -A
git commit -qm "logs: run $STAMP ($OUTCOME)"
git push -q origin "$BRANCH"
echo "published logs to $BRANCH"
