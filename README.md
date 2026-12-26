# AI News

One page with the day's AI headlines from eight sources: TLDR AI, Simon Willison, OpenAI, Anthropic Engineering, The Batch, Hugging Face, Google AI and Hacker News (AI stories with 150+ points).

    python3 collect.py              # collect and rebuild the page data (about 5 seconds)
    python3 collect.py --status     # when each source last worked
    open site/index.html            # the page; no server needed
    pytest                          # tests, no network

Needs Python 3.9 or newer. No packages except `pytest` for the tests.

**How it works.** `collect.py` reads five RSS or Atom feeds plus three public pages, merges the same story from different sources, tags topics by keyword and writes `site/news.js`. Stories are kept for 45 days. If a source fails, its older stories stay and the page says so.

**What is published.** Only headlines, links, dates and topics. Article excerpts stay in `data/`, which git ignores.

**Next.** A daily top 5 with short summaries, a morning schedule, then hosting.
