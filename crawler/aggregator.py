"""Signal aggregator — orchestrates all crawlers."""

import logging

from crawler.rss import crawl_rss
from crawler.reddit import crawl_reddit
from crawler.crypto_news import crawl_crypto_news

log = logging.getLogger(__name__)


def crawl_all_sources() -> int:
    """Run all crawlers sequentially. Returns total new signals."""
    total = 0
    total += crawl_rss()
    total += crawl_reddit()
    total += crawl_crypto_news()
    log.info("All crawlers done: %d total new signals", total)
    return total
