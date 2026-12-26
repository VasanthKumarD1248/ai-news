# AI News

**Live page: https://vasanthkumard1248.github.io/ai-news/**

One page with the day's AI headlines from eight sources: TLDR AI, Simon Willison, OpenAI, Anthropic Engineering, The Batch, Hugging Face, Google AI and Hacker News (AI stories with 150+ points).

    python3 collect.py              # collect and rebuild the page data (about 5 seconds)
    python3 collect.py --status     # when each source last worked
    open site/index.html            # the page; no server needed
    ./install.sh                    # update every hour on this Mac (--off to stop)
    pytest                          # tests, no internet needed

Needs Python 3.9 or newer. No packages except `pytest` for the tests.

**How it works.** `collect.py` reads five RSS or Atom feeds plus three public pages, merges the same story from different sources, tags topics by keyword and writes `site/news.js`. Stories are kept for 45 days. If a source fails, its older stories stay and the page says so.

**What is published.** Only headlines, links, dates and topics. Article excerpts stay in `data/`, which git ignores.

**Automatic updates.** GitHub Actions collects and publishes every hour (`.github/workflows/update.yml`). To run it on a Mac as well, `install.sh` runs a copy from `~/Library/Application Support/ai-news`, because macOS doesn't let scheduled jobs read Documents. Run it again after changing the code. An open page checks for new headlines every 5 minutes and shows a button if you're partway down.
