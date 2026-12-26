import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import collect as c

DAY = c.when("2026-12-20T09:00:00Z")


def s(title, url, source="TLDR AI", date=DAY, **k):
    return c.story(title, url, date, source, **k)


def test_dates_in_every_style():
    for v in ("Sun, 20 Dec 2026 00:00:00 GMT", "2026-12-20T00:00:00+00:00", "Dec 20, 2026", "December 20, 2026"):
        assert c.when(v).date().isoformat() == "2026-12-20"
    assert c.when("soon") is None and c.when(None) is None


def test_clean_url_drops_tracking_but_keeps_real_parameters():
    assert c.clean_url("http://www.a.com/x/?utm_source=tldrai&id=7#top") == "https://a.com/x?id=7"
    assert c.clean_url("javascript:alert(1)") == ""


def test_same_link_merges_and_keeps_both_sources():
    out = c.merge([s("A", "https://a.com/x?utm_source=tldrai")], [s("Another title here", "https://www.a.com/x/", "OpenAI")])
    assert len(out) == 1 and out[0]["sources"] == ["OpenAI", "TLDR AI"]


def test_similar_titles_merge_but_versions_do_not():
    assert len(c.merge([], [s("Mistral releases new open model family", "https://a.com/1"), s("Mistral releases open model family", "https://b.com/2", "Hacker News")])) == 1
    assert len(c.merge([], [s("Introducing the GPT-5 system card", "https://a.com/1"), s("Introducing the GPT-6 system card", "https://a.com/2")])) == 2


def test_running_twice_adds_nothing():
    one = c.merge([], [s("First story about agents", "https://a.com/1"), s("Second story on evals", "https://a.com/2")])
    assert c.merge(one, one) == one


def test_tldr_skips_sponsors_and_reading_time():
    page = ('<article><a href="https://x.com/a?utm_source=tldrai"><h3>Big model &amp; news (4 minute read)</h3></a><div>Text</div></article>'
            '<article><a href="https://ad.com"><h3>Buy this (Sponsor)</h3></a></article>')
    out = c.parse_tldr(page, DAY)
    assert [x["title"] for x in out] == ["Big model & news"]


def test_anthropic_and_batch_cards():
    a = c.parse_anthropic('<article><time>Nov 25, 2026</time><h3 x="1"><a href="/research/rust">Rust</a></h3></article>')
    assert a[0]["url"] == "https://www.anthropic.com/research/rust" and a[0]["date"].startswith("2026-11-25")
    b = c.parse_batch('<article><a href="/the-batch/tag/dec-18-2026">Dec 18, 2026</a><h2>News</h2><p>Hi</p><a href="/the-batch/issue-384"></a></article>'
                      '<article><h3>No date</h3><a href="/the-batch/issue-286"></a></article>')
    assert [x["url"] for x in b] == ["https://www.deeplearning.ai/the-batch/issue-384"]


def test_atom_and_rss():
    atom = '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>T</title><link href="https://a.com"/><published>2026-12-20T00:00:00Z</published><category term="AI"/></entry></feed>'
    rss = "<rss><channel><item><title>T</title><link>https://a.com</link><pubDate>Sun, 20 Dec 2026 00:00:00 GMT</pubDate><category>AI</category></item></channel></rss>"
    for x in (atom, rss):
        d = c.feed(x)[0]
        assert (d["title"], d["link"], d["categories"], d["date"].day) == ("T", "https://a.com", ["ai"], 20)


def test_topics():
    assert c.topics(s("Building agents with MCP", "https://a.com"))[0] == "Agents"
    assert c.topics(s("Merry Christmas", "https://a.com")) == ["Other"]


def test_one_broken_source_keeps_the_rest(tmp_path, monkeypatch):
    now = c.dt.datetime.now(c.UTC)
    def broken():
        raise OSError("down")
    monkeypatch.setattr(c, "SOURCES", {"Good": lambda: [s("Story </script> one", "https://a.com/1", "Good", now, excerpt="private")], "Bad": broken})
    monkeypatch.setattr(c, "STORE", tmp_path / "data/items.json")
    monkeypatch.setattr(c, "PAGE", tmp_path / "news.js")
    monkeypatch.setattr(sys, "argv", ["collect.py"])
    assert c.main() == 0
    raw = c.PAGE.read_text()
    page = json.loads(raw.removeprefix("window.NEWS = ").rstrip().rstrip(";"))
    assert len(page["items"]) == 1 and "excerpt" not in page["items"][0] and "</script>" not in raw
    assert {x["name"]: x["problem"] for x in page["sources"]} == {"Good": False, "Bad": True}


def test_308_redirect_is_followed():
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(308 if self.path == "/old" else 200)
            if self.path == "/old":
                self.send_header("Location", "/new")
            self.end_headers()
            self.wfile.write(b"" if self.path == "/old" else b"arrived")

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert c.get(f"http://127.0.0.1:{srv.server_port}/old") == "arrived"
    finally:
        srv.shutdown()
