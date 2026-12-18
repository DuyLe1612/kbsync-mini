# kbsync-mini

Scrapes a Zendesk help center into clean Markdown, keeps an OpenAI vector store in sync with it once a day (delta only), and backs a support bot ("OptiBot") that answers only from those docs with cited article URLs.

**Daily job logs (public, no sign-in):** [job-logs branch](https://github.com/DuyLe1612/kbsync-mini/blob/job-logs/README.md) · [latest.log](https://github.com/DuyLe1612/kbsync-mini/blob/job-logs/latest.log) · [Actions runs](https://github.com/DuyLe1612/kbsync-mini/actions/workflows/daily-sync.yml)

![OptiBot answering "How do I add a YouTube video?" with cited URLs](docs/screenshot-playground.png)

## Setup & run locally

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.sample .env                              # set OPENAI_API_KEY
python main.py --scrape-only                     # scrape -> data/articles/*.md, no API key needed
python main.py --dry-run                         # show the delta, change nothing
python main.py                                   # scrape + upload delta + log counts
python scripts/ask.py "How do I add a YouTube video?"
pytest && python eval/run_eval.py                # unit tests; 10-question eval -> eval/results.md
```

Docker (runs once, exits 0 on success, 1 on failure; `API_KEY` also works):

```bash
docker build -t kbsync .
docker run --rm -e OPENAI_API_KEY=sk-... kbsync main.py
```

## How it works

| Step | Decision |
|---|---|
| **Scrape** | Public Help Center API (`/api/v2/help_center/en-us/articles.json`), paginated, all ~400 published articles, retry/backoff honouring `Retry-After`. The API body has no nav/header/footer, so no page chrome to strip. |
| **Clean** | BeautifulSoup + markdownify: ATX headings, fenced code (language kept), `/hc/...` links and images made absolute, `#anchor` links kept relative, video iframes → links, one-column NOTE/TIP tables → blockquotes, styles/empty nodes/invisible chars removed. Each file is `<id>-<Title-Slug>.md` (the article URL's last segment) and starts with `# Title` + `Article URL: …`, the line the bot cites. |
| **Chunking** | Static, **1000 tokens, 200 overlap**. Median article is ~1,400 tokens and its H2 sections are a few hundred, so a 1000-token window usually holds a whole procedure (steps + notes); 20% overlap carries a step list across a boundary without the default 800/400's 50% duplicate text. The API doesn't report chunk counts, so they are computed locally with the same window rule (tiktoken `cl100k_base`) and logged. |
| **Citation anchors** | The bot must cite `Article URL:` lines, but with one header per file **57% of chunks had no URL** (measured), and the first eval run returned a correct answer with no citation. The *uploaded* copy therefore repeats `Article URL: …` before each H2/H3 and at least every ~600 tokens (never inside code fences): 99.6% of chunks now carry it, at +15% tokens. `data/articles/` keeps the clean version. |
| **State** | No database. Every vector-store file carries attributes (`article_id`, `content_hash`, `source_updated_at`, `url`, `chunks`, `managed_by`). Each run lists the store and diffs against the fresh scrape, so a stateless container (or a rerun after a crash) always converges. |
| **Delta** | SHA-256 of the rendered Markdown (catches article edits *and* converter changes; `updated_at` kept for audit). New → **add**, hash changed → **update** (new copy is embedded *before* the old one is detached and its File deleted, so there's no gap), same → **skip**. |
| **Deleted articles** | An article in the store but no longer on the site → removed from the store and from `data/articles`. Guard: deletions only run on a full scrape that returned ≥ 50% of the stored article count, so a partial/empty API response can't wipe the store. Failed or duplicate files from an interrupted run are cleaned up. |
| **Logs** | `SUMMARY added=… updated=… skipped=… deleted=… failed=… files_uploaded=… chunks_embedded=… store_files=… store_chunks=…` plus `artifacts/last_run.json`. |
| **Schedule** | GitHub Actions cron (03:23 UTC daily) builds and runs the same Docker image on GitHub's cloud runners, with the key from repo secrets; `concurrency` prevents overlapping runs. Picked over Render/Railway/DigitalOcean because it is free and its logs can be public. The runner's disk is wiped after every run, as on a Render cron job, and that is fine: the job keeps no local state. Each run re-scrapes, rebuilds the diff from the vector store's attributes and uploads only the delta (a no-op day logs `skipped=399 files_uploaded=0`), so moving to any container cron only needs the env vars. Caveats: GitHub can delay scheduled runs, and disables cron after 60 days without repo activity. Logs go to the job summary, a 90-day artefact, and the `job-logs` branch. |

## Assistant

OpenAI Playground → new prompt, model `gpt-5.5`, the verbatim system prompt (also in `kbsync/assistant.py`), tool **File search** on the `optibot-kb` vector store (filled only by `main.py`, never by drag-and-drop). `scripts/ask.py` and the eval use the same setup through the Responses API. Current store: **399 files, 1,039 chunks**.

**Model choice:** on the citation-sensitive questions (3 runs each) `gpt-5.4-mini` left out the `Article URL:` lines about 20% of the time and `gpt-5.4` cited up to 6 (limit 3). `gpt-5.5` cited 1–2 correct URLs every time and said the docs don't cover a competitor question before offering OptiSigns help.

## Tests & CI

`pytest` covers the converter (headings, code, links, media, tables, cleanup), delta planning (add/update/skip/delete, guard, failed/duplicate cleanup), sync runs against an in-memory store (update order, failed update keeps the old copy, deletion), API pagination and eval grading. CI runs ruff, pytest, a Docker build and a live 5-article scrape on every push. `eval/questions.json` holds 10 questions, 4 of them outside the docs (weather, code, a competitor product, sports) that the bot must decline. Checks: at least one `Article URL:` that is a real article and the expected one, at most 3 URLs and 5 bullets, plus an LLM judge for answered vs declined. **10/10 on two consecutive runs**; answers in [`eval/results.md`](eval/results.md).
