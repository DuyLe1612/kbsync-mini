"""Turn Zendesk article HTML into clean, self-contained Markdown.

The article body from the API already excludes site chrome (nav, header,
footer, sidebars), so the work here is normalising the editor's output:

* headings, lists, emphasis and fenced code blocks are kept;
* path-relative URLs (``/hc/...``, ``//cdn...``) are resolved against the
  article URL so they still work once the file leaves the site, while in-page
  ``#anchor`` links are kept relative;
* embedded videos become plain links (an <iframe> means nothing in Markdown);
* one-column "NOTE / TIP" tables become blockquotes, real tables stay tables;
* inline styles, editor ids, empty paragraphs and invisible characters go.
"""

from __future__ import annotations

import hashlib
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag
from markdownify import MarkdownConverter

# Tags that never carry article content.
_DROP_TAGS = (
    "script", "style", "noscript", "form", "button", "input", "select",
    "textarea", "nav", "header", "footer", "aside", "svg", "canvas", "colgroup",
)
_INVISIBLE = dict.fromkeys(map(ord, "​‌‍⁠﻿"), None)
_YOUTUBE_EMBED = re.compile(r"(?:youtube(?:-nocookie)?\.com/embed/|youtu\.be/)([\w-]{6,})")
_VIMEO_EMBED = re.compile(r"player\.vimeo\.com/video/(\d+)")
_SAFE_SLUG = re.compile(r"[^A-Za-z0-9_-]+")


class _Converter(MarkdownConverter):
    """markdownify with GitHub-flavoured tweaks."""

    def convert_pre(self, el, text, parent_tags):  # noqa: D401 - markdownify hook
        code = el.get_text()
        lang = ""
        code_el = el.find("code")
        classes = (code_el.get("class") if isinstance(code_el, Tag) else None) or []
        for cls in classes:
            if cls.startswith("language-") and cls != "language-auto":
                lang = cls.removeprefix("language-")
        fence = "~~~" if "```" in code else "```"
        return f"\n\n{fence}{lang}\n{code.rstrip()}\n{fence}\n\n"

    def convert_td(self, el, text, parent_tags):
        return " " + _cell(text) + " |"

    def convert_th(self, el, text, parent_tags):
        return " " + _cell(text) + " |"


def _cell(text: str) -> str:
    """Table cells must stay on one line in GFM."""
    text = re.sub(r"\n{2,}", "<br>", text.strip())
    return text.replace("\n", " ").replace("|", r"\|").strip()


def _md(html_or_soup) -> str:
    return _Converter(
        heading_style="ATX",
        bullets="-",
        strong_em_symbol="*",
        escape_underscores=False,
        escape_asterisks=False,
        table_infer_header=True,
    ).convert(str(html_or_soup))


def _absolute(url: str, base_url: str) -> str:
    url = url.strip()
    # In-page anchors stay relative: they are the article's own table of contents.
    if not url or url.startswith(("#", "mailto:", "tel:", "data:", "javascript:")):
        return url
    return urljoin(base_url, url)


def _video_link(src: str, base_url: str) -> str:
    src = _absolute(src, base_url)
    if m := _YOUTUBE_EMBED.search(src):
        return f"https://www.youtube.com/watch?v={m.group(1)}"
    if m := _VIMEO_EMBED.search(src):
        return f"https://vimeo.com/{m.group(1)}"
    return src


def _is_callout_table(table: Tag) -> bool:
    """Zendesk 'NOTE'/'TIP' boxes are tables with exactly one column."""
    rows = table.find_all("tr")
    return bool(rows) and all(len(r.find_all(["td", "th"], recursive=False)) == 1 for r in rows)


def _clean(soup: BeautifulSoup, base_url: str) -> None:
    for tag in soup.find_all(_DROP_TAGS):
        tag.decompose()

    # Embedded media -> plain links.
    for tag in soup.find_all(["iframe", "video", "embed", "object"]):
        src = tag.get("src") or tag.get("data")
        if not src and (source := tag.find("source")):
            src = source.get("src")
        if not src:
            tag.decompose()
            continue
        title = (tag.get("title") or "").strip()
        link = soup.new_tag("a", href=_video_link(src, base_url))
        link.string = f"Watch video: {title}" if title else "Watch video"
        p = soup.new_tag("p")
        p.append(link)
        tag.replace_with(p)

    # Named anchors (<a name="Step1"></a>) only exist as jump targets.
    for a in soup.find_all("a"):
        if not a.get("href"):
            a.unwrap()
            continue
        a["href"] = _absolute(a["href"], base_url)

    for img in soup.find_all("img"):
        src = img.get("src")
        if not src:
            img.decompose()
            continue
        img["src"] = _absolute(src, base_url)
        for attr in ("width", "height", "style", "title"):
            img.attrs.pop(attr, None)

    # One-column callout tables -> blockquote (reads naturally, chunks well).
    for table in soup.find_all("table"):
        if not _is_callout_table(table):
            continue
        quote = soup.new_tag("blockquote")
        for cell in table.find_all(["td", "th"]):
            block = soup.new_tag("div")
            for child in list(cell.contents):
                block.append(child.extract())
            quote.append(block)
        holder = table.parent if table.parent and table.parent.name == "figure" else table
        holder.replace_with(quote)

    # <figure> wrappers and presentational spans add nothing.
    for tag in soup.find_all(["figure", "span", "font", "u", "section", "article"]):
        tag.unwrap()

    for p in soup.find_all("p"):
        if not p.get_text(strip=True) and not p.find(["img", "a"]):
            p.decompose()

    # The document title is the only H1; demote any H1 inside the body.
    for h1 in soup.find_all("h1"):
        h1.name = "h2"


def _tidy(md: str) -> str:
    md = md.translate(_INVISIBLE).replace("\xa0", " ")
    lines = [line.rstrip() for line in md.splitlines()]
    md = "\n".join(lines)
    md = re.sub(r"\n{3,}", "\n\n", md)
    # Consecutive horizontal rules (editor uses <hr> as section dividers).
    md = re.sub(r"(?:\n---\n)(?:\s*---\n)+", "\n---\n", md)
    return md.strip() + "\n"


def html_to_markdown(html: str, base_url: str) -> str:
    """Convert one article body to Markdown, resolving links against base_url."""
    soup = BeautifulSoup(html or "", "html.parser")
    _clean(soup, base_url)
    return _tidy(_md(soup))


def render_article(title: str, url: str, body_html: str) -> str:
    """Full Markdown document: title, canonical URL (used for citations), body."""
    body = html_to_markdown(body_html, url)
    return f"# {title.strip()}\n\nArticle URL: {url}\n\n{body}"


def article_slug(article_id: int, html_url: str) -> str:
    """`<id>-<Title-Slug>`: the last segment of the article URL, filesystem-safe."""
    tail = urlparse(html_url).path.rstrip("/").rsplit("/", 1)[-1]
    if not tail.startswith(str(article_id)):
        tail = str(article_id)
    return _SAFE_SLUG.sub("-", tail).strip("-")[:120]


def content_hash(markdown: str) -> str:
    return hashlib.sha256(markdown.encode("utf-8")).hexdigest()
