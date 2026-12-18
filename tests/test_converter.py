from kbsync.converter import article_slug, content_hash, html_to_markdown, render_article

BASE = "https://support.optisigns.com/hc/en-us/articles/123-How-to-Test"


def md(html: str) -> str:
    return html_to_markdown(html, BASE)


def test_headings_are_atx_and_body_h1_is_demoted():
    out = md("<h1>Big</h1><h2>Setup</h2><h3>Step</h3><p>text</p>")
    assert "## Big" in out
    assert "## Setup" in out
    assert "### Step" in out
    assert "\n# " not in "\n" + out


def test_code_block_is_fenced_with_language_and_verbatim():
    html = '<pre><code class="language-python">def f():\n    return 1  # keep *this*\n</code></pre>'
    out = md(html)
    assert "```python\ndef f():\n    return 1  # keep *this*\n```" in out


def test_auto_language_is_dropped_and_shell_comment_not_turned_into_heading():
    out = md('<pre class="wysiwyg-code-block"><code class="language-auto"># comment\nrun</code></pre>')
    assert "```\n# comment\nrun\n```" in out


def test_inline_code_kept():
    assert "`--silent`" in md("<p>Use <code>--silent</code> flag</p>")


def test_relative_links_resolved_and_anchors_kept_relative():
    out = md('<p><a href="/hc/en-us/articles/9-Other">other</a> <a href="#Step1">jump</a> '
             '<a href="mailto:support@optisigns.com">mail</a></p>')
    assert "[other](https://support.optisigns.com/hc/en-us/articles/9-Other)" in out
    assert "[jump](#Step1)" in out
    assert "[mail](mailto:support@optisigns.com)" in out


def test_named_anchor_targets_are_removed():
    out = md('<p><a name="Step1"></a></p><h2>Step 1</h2>')
    assert out.strip() == "## Step 1"


def test_images_get_absolute_src_and_alt_kept():
    out = md('<p><img src="/hc/article_attachments/42" alt="Add Screen button" width="300"></p>')
    assert "![Add Screen button](https://support.optisigns.com/hc/article_attachments/42)" in out


def test_scripts_styles_nav_removed():
    html = ("<nav>Home &gt; Docs</nav><script>track()</script><style>p{}</style>"
            "<p>Real content</p><footer>(c) site</footer>")
    out = md(html)
    assert out.strip() == "Real content"


def test_youtube_iframe_becomes_watch_link():
    out = md('<iframe src="//www.youtube-nocookie.com/embed/GyWZd10ure0"></iframe>')
    assert "[Watch video](https://www.youtube.com/watch?v=GyWZd10ure0)" in out


def test_video_tag_becomes_titled_link():
    out = md('<video title="Turn off AI" src="https://support.optisigns.com/hc/article_attachments/5"></video>')
    assert "[Watch video: Turn off AI](https://support.optisigns.com/hc/article_attachments/5)" in out


def test_one_column_callout_table_becomes_blockquote():
    html = ('<figure class="wysiwyg-table"><table><tbody>'
            "<tr><td><p><strong>NOTE</strong></p></td></tr>"
            "<tr><td>Files in Trash still count toward storage.</td></tr>"
            "</tbody></table></figure>")
    out = md(html)
    assert "> **NOTE**" in out
    assert "> Files in Trash still count toward storage." in out
    assert "|" not in out


def test_real_table_stays_gfm_table():
    html = ("<table><tr><th>Plan</th><th>Screens</th></tr>"
            "<tr><td>Free</td><td>3</td></tr></table>")
    out = md(html)
    assert "| Plan | Screens |" in out
    assert "| Free | 3 |" in out


def test_whitespace_and_invisible_chars_normalised():
    out = md("<p>a b​</p><p>&nbsp;</p><p></p><hr><hr><p>c</p>")
    assert "a b" in out
    assert "​" not in out
    assert "\n\n\n" not in out
    assert out.count("---") == 1


def test_render_article_has_title_and_citation_line():
    out = render_article("How to Test", BASE, "<p>Body</p>")
    assert out.startswith("# How to Test\n\nArticle URL: " + BASE + "\n\nBody\n")


def test_slug_matches_url_segment_and_is_filesystem_safe():
    assert article_slug(123, BASE) == "123-How-to-Test"
    assert article_slug(5, "https://x/hc/en-us/articles/5-Caf%C3%A9-Menu?x=1") == "5-Caf-C3-A9-Menu"
    assert article_slug(7, "https://x/hc/en-us/articles/") == "7"


def test_content_hash_is_stable_and_sensitive():
    assert content_hash("a") == content_hash("a")
    assert content_hash("a") != content_hash("a ")
