# kbsync-mini

Scrapes a Zendesk help center into clean Markdown, keeps an OpenAI vector store in sync with it once a day (delta only), and backs a support bot ("OptiBot") that answers only from those docs with cited article URLs.

**Daily job logs (public, no sign-in):** [job-logs branch](https://github.com/DuyLe1612/kbsync-mini/blob/job-logs/README.md) · [latest.log](https://github.com/DuyLe1612/kbsync-mini/blob/job-logs/latest.log) · [latest.json](https://github.com/DuyLe1612/kbsync-mini/blob/job-logs/latest.json)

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
pytest                                           # 60 unit tests (also run in CI)
```

Docker (runs once, exits 0 on success, 1 on failure; `API_KEY` also works):

```bash
docker build -t kbsync .
docker run --rm -e OPENAI_API_KEY=sk-... kbsync main.py
```

## How it works

- **Scrape → Markdown:** all ~400 articles from the public Help Center API, converted with BeautifulSoup + markdownify (headings, fenced code, links, images kept; styles and empty nodes dropped). One `<id>-<slug>.md` per article, starting with `# Title` and `Article URL: …`.
- **Chunking:** static, **1000 tokens with 200 overlap**. The median article is ~1,400 tokens, so a 1000-token window usually holds a whole procedure, and 20% overlap carries a step list across a boundary. The uploaded copy repeats `Article URL:` before each heading so 99.6% of chunks can be cited (57% without it). Each run logs files and chunks embedded.
- **Delta:** each vector-store file carries `article_id` and a SHA-256 `content_hash` as attributes, so the job needs no database. New → **added**, hash changed → **updated** (new copy embedded before the old one is removed), same → **skipped**; articles gone from the site are deleted, behind a guard against partial scrapes. Log line: `SUMMARY added=… updated=… skipped=… deleted=… files_uploaded=… chunks_embedded=…`.
- **Daily job:** a **DigitalOcean App Platform** scheduled job (`23 3 * * *` UTC) runs this Docker image ([`.do/app.yaml`](.do/app.yaml)); keys are encrypted env vars. Each run commits its log to the public `job-logs` branch.
- **Assistant:** OpenAI Playground, model `gpt-5.5`, the verbatim system prompt, File search on the `optibot-kb` store (399 files, 1,039 chunks), filled only through the API.

Design decisions, model choice and the 10-question eval (10/10): [`docs/DESIGN.md`](docs/DESIGN.md).
