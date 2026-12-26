#!/usr/bin/env python3
"""Collect AI news from eight public sources into site/news.js.

    python3 collect.py            fetch everything, merge with what is stored, rebuild the page data
    python3 collect.py --status   show when each source last worked

Standard library only. One source failing never stops the others: its older stories stay.
The page gets headlines, links, dates and topics. Excerpts stay in data/ (not published), for the summary step later.
"""
import concurrent.futures as cf
import datetime as dt
import email.utils
import html
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STORE = ROOT / "data" / "items.json"
PAGE = ROOT / "site" / "news.js"
UTC = dt.timezone.utc
KEEP_DAYS = 45          # The Batch and Anthropic Engineering publish slowly
AGENT = "ai-news-reader/1.0"

TOPICS = [              # first match is the main topic; a story can have up to two
    ("Agents", r"\bagents?\b|agentic|\bMCP\b|tool[- ](use|calling)|computer use|multi-agent|harness|sandbox"),
    ("RAG and search", r"\bRAG\b|retriev|embedding|vector|semantic search|knowledge base|rerank"),
    ("Evaluation and safety", r"\beval(s|uat\w*)?\b|benchmark|safety|red[- ]team|jailbreak|alignment|misbehav|hallucinat|guardrail|interpretab|prompt injection|security|vulnerab"),
    ("Open models", r"open[- ](weights?|source|models?)|llama|qwen|mistral|deepseek|gemma|hugging ?face|quanti[sz]|ollama|gguf|\bMLX\b|\bLFM\d|on[- ]device|laptop|\d+B\b"),
    ("Coding", r"\bcod(e|ing|ex)\b|developer|programming|software|github|\bCLI\b|\bAPI\b|\bSDK\b|\bIDE\b|rust\b|python"),
    ("Business", r"enterprise|business|revenue|funding|raises|invest|\bIPO\b|customers?|partner|pricing|market|jobs?\b|regulat|policy|lawsuit|court|acqui"),
    ("Models and research", r"\bGPT|claude|gemini|grok|\bLLMs?\b|model|training|reasoning|research|paper|transformer|diffusion|multimodal|image|video|voice|robot"),
]
AI_WORDS = re.compile("|".join(rx for _, rx in TOPICS[:4]) + r"|\bAI\b|\bML\b|machine learning|openai|anthropic|\bGPT|claude|gemini|\bLLMs?\b|neural|chatbot|copilot", re.I)
OPENAI_SKIP = {"global affairs", "brand story", "company", "webinar", "events"}


# ---------- helpers ----------
class Redirects(urllib.request.HTTPRedirectHandler):
    """Python before 3.11, which macOS ships, doesn't follow a 308 redirect."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, 301 if code == 308 else code, msg, headers, newurl)

    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_301


OPENER = urllib.request.build_opener(Redirects)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with OPENER.open(req, timeout=25) as r:
        return r.read().decode("utf-8", "replace")


def text(s):
    """HTML to one line of plain text."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(s or "")))).strip()


def when(s):
    """Any of the date styles used by the sources, as an aware UTC datetime. None if unreadable."""
    s = (s or "").strip()
    for read in (email.utils.parsedate_to_datetime,
                 lambda v: dt.datetime.fromisoformat(v.replace("Z", "+00:00")),
                 lambda v: dt.datetime.strptime(v, "%b %d, %Y"),
                 lambda v: dt.datetime.strptime(v, "%B %d, %Y")):
        try:
            d = read(s)
            return (d if d.tzinfo else d.replace(tzinfo=UTC)).astimezone(UTC)
        except (ValueError, TypeError, IndexError):
            continue
    return None


def clean_url(u):
    """Same article, same address: drops tracking parameters, fragments and a trailing slash."""
    p = urllib.parse.urlsplit(html.unescape(u.strip()))
    if p.scheme not in ("http", "https") or not p.netloc:
        return ""
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not re.match(r"utm_|ref$|source$|fbclid|gclid", k)]
    return urllib.parse.urlunsplit(("https", p.netloc.lower().removeprefix("www."), p.path.rstrip("/"), urllib.parse.urlencode(q), ""))


def story(title, url, date, source, excerpt="", points=0):
    return {"title": text(title), "url": html.unescape(url.strip()), "date": date.isoformat() if date else "", "sources": [source],
            "excerpt": text(excerpt)[:600], "points": points}


def feed(xml):
    """RSS items or Atom entries as dicts."""
    out = []
    for e in ET.fromstring(xml).iter():
        if e.tag.split("}")[-1] not in ("item", "entry"):
            continue
        d = {"categories": []}
        for c in e:
            tag = c.tag.split("}")[-1]
            if tag == "category":
                d["categories"].append((c.text or c.get("term") or "").strip().lower())
            elif tag == "link" and c.get("href"):
                if c.get("rel", "alternate") == "alternate":
                    d["link"] = c.get("href")
            else:
                d.setdefault(tag, "".join(c.itertext()))
        d["date"] = when(d.get("pubDate") or d.get("published") or d.get("updated"))
        out.append(d)
    return out


# ---------- sources ----------
def parse_tldr(page, date):
    out = []
    for a in re.findall(r"<article.*?</article>", page, re.S):
        m = re.search(r'href="([^"]+)".*?<h3[^>]*>(.*?)</h3>(.*)', a, re.S)
        if not m:
            continue
        title = text(m.group(2))
        if re.search(r"\(sponsor\)", title, re.I):
            continue
        out.append(story(re.sub(r"\s*\((\d+ minute read|GitHub Repo|Website|Tool)\)$", "", title, flags=re.I), m.group(1), date, "TLDR AI", m.group(3)))
    return out


def tldr():
    out = []
    for issue in feed(get("https://tldr.tech/api/rss/ai"))[:5]:
        out += parse_tldr(get(issue["link"].strip()), issue["date"])
    return out


def willison():
    return [story(d["title"], d["link"], d["date"], "Simon Willison", d.get("summary") or d.get("content")) for d in feed(get("https://simonwillison.net/atom/everything/"))
            if AI_WORDS.search(d["title"] + " " + " ".join(d["categories"]) + " " + text(d.get("summary") or d.get("content")))]


def openai():
    return [story(d["title"], d["link"], d["date"], "OpenAI", d.get("description")) for d in feed(get("https://openai.com/news/rss.xml"))
            if d["date"] and not OPENAI_SKIP & set(d["categories"])][:60]


def parse_anthropic(page):
    out = []
    for a in re.findall(r"<article.*?</article>", page, re.S):
        m = re.search(r'<h[23][^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', a, re.S)
        d = re.search(r"<time[^>]*>(.*?)</time>", a, re.S)
        if m and d and when(text(d.group(1))):
            out.append(story(m.group(2), urllib.parse.urljoin("https://www.anthropic.com", m.group(1)), when(text(d.group(1))), "Anthropic Engineering"))
    return out


def anthropic():
    return parse_anthropic(get("https://www.anthropic.com/engineering"))


def parse_batch(page):
    """Only issues that show their date on the card. The page also carries old promotions without one."""
    out = []
    for a in re.findall(r"<article.*?</article>", page, re.S):
        link = re.search(r'href="(/the-batch/(?!tag/)[a-z0-9-]+)/?"', a)
        head = re.search(r"<h[23][^>]*>(.*?)</h[23]>", a, re.S)
        date = re.search(r"\b([A-Z][a-z]{2,8} \d{1,2}, \d{4})\b", text(a))
        if link and head and date and when(date.group(1)):
            p = re.search(r"<p[^>]*>(.*?)</p>", a, re.S)
            out.append(story(head.group(1), "https://www.deeplearning.ai" + link.group(1), when(date.group(1)), "The Batch", p.group(1) if p else ""))
    return out


def batch():
    return parse_batch(get("https://www.deeplearning.ai/the-batch/"))


def huggingface():
    return [story(d["title"], d["link"], d["date"], "Hugging Face", d.get("description")) for d in feed(get("https://huggingface.co/blog/feed.xml"))]


def google():
    return [story(d["title"], d["link"], d["date"], "Google AI", d.get("description")) for d in feed(get("https://blog.google/technology/ai/rss/"))]


def hackernews():
    out = []
    for d in feed(get("https://hnrss.org/newest?q=AI&points=150")):
        if AI_WORDS.search(d["title"]):
            p = re.search(r"Points:\s*(\d+)", text(d.get("description")))
            out.append(story(d["title"], d["link"], d["date"], "Hacker News", points=int(p.group(1)) if p else 0))
    return out


SOURCES = {"TLDR AI": tldr, "Simon Willison": willison, "OpenAI": openai, "Anthropic Engineering": anthropic,
           "The Batch": batch, "Hugging Face": huggingface, "Google AI": google, "Hacker News": hackernews}


# ---------- merge, topics, output ----------
STOP = set("the a an of to in on for and or is are with how why what from by at its it this that new now as be your our we you i".split())


def words(title):
    return {w for w in re.findall(r"[a-z0-9.]+", title.lower()) if w not in STOP and len(w) > 1}


def same(a, b):
    if clean_url(a["url"]) == clean_url(b["url"]):
        return True
    x, y = words(a["title"]), words(b["title"])
    if min(len(x), len(y)) < 3 or abs((when(a["date"]) - when(b["date"])).days) > 4:
        return False
    if set(re.findall(r"\d[\d.]*", a["title"])) != set(re.findall(r"\d[\d.]*", b["title"])):   # "GPT-5" and "GPT-6" are different stories
        return False
    return len(x & y) / len(x | y) >= 0.6


def merge(old, new):
    """One entry per story. The earliest date and every source are kept."""
    out = []
    for s in sorted(old + new, key=lambda s: s["date"]):
        if not s["title"] or not s["date"] or not clean_url(s["url"]):
            continue
        hit = next((o for o in out if same(o, s)), None)
        if hit:
            hit["sources"] = sorted(set(hit["sources"]) | set(s["sources"]))
            hit["points"] = max(hit["points"], s["points"])
            hit["excerpt"] = max(hit["excerpt"], s["excerpt"], key=len)
        else:
            out.append(dict(s))
    return out


def topics(s):
    found = [n for n, rx in TOPICS if re.search(rx, s["title"], re.I)]
    if not found:
        found = [n for n, rx in TOPICS if re.search(rx, s["excerpt"][:300], re.I)][:1]
    return found[:2] or ["Other"]


def main():
    db = json.loads(STORE.read_text()) if STORE.exists() else {"items": [], "status": {}}
    if "--status" in sys.argv:
        for n in SOURCES:
            print(f"{n:22} {db['status'].get(n, 'never read')}")
        return 0
    now = dt.datetime.now(UTC)

    def read(name):
        try:
            got = SOURCES[name]()
            return name, got, "" if got else "the source returned no stories"
        except Exception as e:                      # a broken source must not stop the rest
            return name, [], f"{type(e).__name__}: {e}"[:160]
    new = []
    with cf.ThreadPoolExecutor(8) as pool:
        for name, got, err in pool.map(read, SOURCES):
            st = db["status"].setdefault(name, {})
            st["error"] = err
            if got:
                st.update(ok=now.isoformat(), stories=len(got))
            new += got
            print(f"{name:22} {len(got):4} stories {('PROBLEM: ' + err) if err else ''}")
    cut = (now - dt.timedelta(days=KEEP_DAYS)).isoformat()
    fresh = [s for s in new if cut <= s["date"] <= (now + dt.timedelta(days=1)).isoformat()]
    items = merge([s for s in db["items"] if s["date"] >= cut], fresh)
    items.sort(key=lambda s: s["date"], reverse=True)
    STORE.parent.mkdir(exist_ok=True)
    STORE.write_text(json.dumps({"items": items, "status": db["status"]}, ensure_ascii=False, indent=1))
    public = [{"title": s["title"], "url": s["url"], "date": s["date"], "sources": s["sources"], "topics": topics(s), "points": s["points"]} for s in items]
    status = [{"name": n, "ok": v.get("ok", ""), "problem": bool(v.get("error"))} for n, v in db["status"].items()]
    data = json.dumps({"updated": now.isoformat(), "items": public, "sources": status}, ensure_ascii=False).replace("</", "<\\/")
    PAGE.write_text("window.NEWS = " + data + ";\n")
    print(f"{len(items)} stories on the page, {sum(len(s['sources']) > 1 for s in items)} covered by more than one source")
    return 0 if new else 1


if __name__ == "__main__":
    sys.exit(main())
