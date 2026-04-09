"""RSS news crawler — BBC, NYT, Reuters, Politico, 538, ESPN, Bloomberg."""

import logging
import time

import feedparser

import db as database

log = logging.getLogger(__name__)

RSS_FEEDS = {
    "bbc": "http://feeds.bbci.co.uk/news/world/rss.xml",
    "reuters": "https://www.rss-bridge.org/bridge01/?action=display&bridge=ReutersBridge&feed=world&format=Atom",
    "politico": "https://rss.politico.com/politics-news.xml",
    "espn": "https://www.espn.com/espn/rss/news",
    "coindesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "theblock": "https://www.theblock.co/rss.xml",
    "538": "https://abcnews.go.com/abcnews/538/rss",
}


def crawl_rss() -> int:
    """Crawl all RSS feeds and insert new signals. Returns count of new signals."""
    total_new = 0
    for source, url in RSS_FEEDS.items():
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:20]:  # cap per feed
                title = entry.get("title", "").strip()
                link = entry.get("link", "").strip()
                if not title or not link:
                    continue

                summary = entry.get("summary", "")
                if hasattr(summary, "__len__") and len(summary) > 4000:
                    summary = summary[:4000]

                pub_time = entry.get("published_parsed") or entry.get("updated_parsed")
                pub_ts = int(time.mktime(pub_time)) if pub_time else int(time.time())

                result = database.insert_signal(
                    source=f"rss_{source}",
                    url=link,
                    title=title,
                    body=summary,
                    published_at=pub_ts,
                )
                if result is not None:
                    total_new += 1

            log.info("RSS %s: parsed %d entries", source, len(feed.entries))
        except Exception as e:
            log.warning("RSS %s failed: %s", source, e)

    log.info("RSS crawl done: %d new signals", total_new)
    return total_new
