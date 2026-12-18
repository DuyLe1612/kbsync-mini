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
