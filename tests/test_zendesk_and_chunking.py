import pytest

from kbsync.chunking import chunk_count
from kbsync.zendesk import fetch_articles, iter_articles


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, pages):
        self.pages = pages
        self.urls = []

    def get(self, url, timeout):
        self.urls.append(url)
        return FakeResponse(self.pages[len(self.urls) - 1])


def raw(aid, draft=False):
    return {"id": aid, "title": f" T{aid} ", "html_url": f"https://s/hc/en-us/articles/{aid}-T",
            "body": "<p>x</p>", "updated_at": "2026-01-01T00:00:00Z", "draft": draft}


def test_pagination_follows_next_page_and_skips_drafts():
    session = FakeSession([
        {"articles": [raw(1), raw(2, draft=True)], "next_page": "https://s/page2"},
        {"articles": [raw(3)], "next_page": None},
    ])
    arts = list(iter_articles("https://s", session=session))
    assert [a.id for a in arts] == [1, 3]
    assert arts[0].title == "T1"
    assert session.urls[1] == "https://s/page2"


def test_fetch_articles_respects_limit(monkeypatch):
    import kbsync.zendesk as z

    monkeypatch.setattr(z, "iter_articles", lambda *a, **k: iter([1, 2, 3, 4]))
    assert fetch_articles("https://s", limit=2) == [1, 2]


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [(0, 0), (1, 1), (1000, 1), (1001, 2), (1800, 2), (1801, 3), (4200, 5)],
)
def test_chunk_count_static_window(tokens, expected):
    # window 1000, step 800
    assert chunk_count(tokens, 1000, 200) == expected


def test_chunk_count_rejects_overlap_over_half():
    with pytest.raises(ValueError):
        chunk_count(10, 100, 60)


URL = "https://s/hc/en-us/articles/1-T"


def test_citation_anchor_before_each_section_heading():
    from kbsync.chunking import with_citation_anchors

    md = f"# T\n\nArticle URL: {URL}\n\nintro\n\n## A\n\ntext\n\n### B\n\nmore\n\n#### C\n\nx\n"
    out = with_citation_anchors(md, URL)
    assert out.count(f"Article URL: {URL}") == 3  # header + H2 + H3, not H4
    assert out.index("## A") > out.index("intro")
    assert f"Article URL: {URL}\n\n## A" in out


def test_citation_anchors_every_n_tokens_but_never_inside_code():
    from kbsync.chunking import with_citation_anchors

    code = "```\n" + "\n\n".join(f"line {i}" for i in range(50)) + "\n```"
    paras = "\n\n".join(f"paragraph {i} " + "word " * 40 for i in range(20))
    md = f"# T\n\nArticle URL: {URL}\n\n{code}\n\n{paras}\n"
    out = with_citation_anchors(md, URL, every_tokens=100)
    fenced = out[out.index("```"): out.rindex("```")]
    assert "Article URL" not in fenced
    assert out.count("Article URL:") >= 5


def test_no_header_means_unchanged():
    from kbsync.chunking import with_citation_anchors

    assert with_citation_anchors("# T\n\nbody\n", URL) == "# T\n\nbody\n"
