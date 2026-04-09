"""Reddit public JSON API crawler (no auth needed)."""

import logging
import time

import requests

import db as database

log = logging.getLogger(__name__)

SUBREDDITS = ["polymarket", "politics", "worldnews", "cryptocurrency", "nba", "nfl"]
USER_AGENT = "PolymarketAgent/1.0 (research bot)"


def crawl_reddit() -> int:
    """Crawl hot posts from target subreddits. Returns count of new signals."""
    total_new = 0
    for sub in SUBREDDITS:
        try:
            url = f"https://www.reddit.com/r/{sub}/hot.json?limit=25"
            resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=10)
            resp.raise_for_status()
            data = resp.json()

            posts = data.get("data", {}).get("children", [])
            for post in posts:
                d = post.get("data", {})
                title = d.get("title", "").strip()
                permalink = d.get("permalink", "")
                if not title or not permalink:
                    continue

                full_url = f"https://reddit.com{permalink}"
                selftext = (d.get("selftext") or "")[:4000]
                created_utc = int(d.get("created_utc", time.time()))

                result = database.insert_signal(
                    source=f"reddit_{sub}",
                    url=full_url,
                    title=title,
                    body=selftext,
                    published_at=created_utc,
                )
                if result is not None:
                    total_new += 1

            log.info("Reddit r/%s: parsed %d posts", sub, len(posts))
            time.sleep(1)  # be polite
        except Exception as e:
            log.warning("Reddit r/%s failed: %s", sub, e)

    log.info("Reddit crawl done: %d new signals", total_new)
    return total_new
