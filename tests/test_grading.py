from kbsync.grading import article_id, check_in_scope, cited_urls, list_items

GOOD = """To add a YouTube video:
- Go to **Files/Assets** > **Apps** and pick **YouTube**.
- Paste the video URL and save.
- Assign it to a screen.

Article URL: https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns
"""


def test_cited_urls_and_ids():
    urls = cited_urls(GOOD + "Article URL: <https://support.optisigns.com/hc/en-us/articles/42-X>.")
    assert [article_id(u) for u in urls] == ["360051014713", "42"]


def test_list_items_counts_bullets_and_numbers_but_not_citation_lines():
    assert list_items(GOOD) == 3
    assert list_items("1. a\n2) b\n• c\n* d\n- Article URL: https://x/articles/1") == 4


def test_good_answer_passes_all_checks():
    checks = check_in_scope(GOOD, ["360051014713"], {"360051014713"})
    assert all(checks.values()), checks


def test_too_many_bullets_and_unknown_citation_fail():
    answer = "\n".join(f"- step {i}" for i in range(6)) + "\nArticle URL: https://s/hc/articles/999-Fake"
    checks = check_in_scope(answer, ["1"], {"1"})
    assert not checks["max_5_bullets"]
    assert not checks["citations_exist"]
    assert not checks["expected_article_cited"]


def test_missing_citation_fails():
    assert not check_in_scope("Just do it.", ["1"], {"1"})["has_citation"]
