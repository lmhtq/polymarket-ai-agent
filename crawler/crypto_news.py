"""Crypto-specific news crawler — CoinDesk, TheBlock RSS (supplement to main RSS)."""

import logging
import time

import feedparser

import db as database

log = logging.getLogger(__name__)

# Crypto-focused feeds (some overlap with rss.py but deduplicated by URL)
CRYPTO_FEEDS = {
    "cointelegraph": "https://cointelegraph.com/rss",
    "decrypt": "https://decrypt.co/feed",
    "blockworks": "https://blockworks.co/feed",
}


def crawl_crypto_news() -> int:
    """Crawl crypto-specific RSS feeds. Returns count of new signals."""
    total_new = 0
    for source, url in CRYPTO_FEEDS.items():
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:15]:
                title = entry.get("title", "").strip()
                link = entry.get("link", "").strip()
                if not title or not link:
                    continue

                summary = (entry.get("summary") or "")[:4000]
                pub_time = entry.get("published_parsed") or entry.get("updated_parsed")
                pub_ts = int(time.mktime(pub_time)) if pub_time else int(time.time())

                result = database.insert_signal(
                    source=f"crypto_{source}",
                    url=link,
                    title=title,
                    body=summary,
                    published_at=pub_ts,
                )
                if result is not None:
                    total_new += 1

            log.info("Crypto %s: parsed %d entries", source, len(feed.entries))
        except Exception as e:
            log.warning("Crypto %s failed: %s", source, e)

    log.info("Crypto news crawl done: %d new signals", total_new)
    return total_new
