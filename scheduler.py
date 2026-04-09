"""Polymarket Agent — main scheduler with multi-frequency loops."""

import asyncio
import logging
import signal
import sys
import time
from datetime import datetime, timezone

import config
import db as database
import notify
from crawler.polymarket import sync_markets, snapshot_prices, detect_anomalies

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("scheduler")

_shutdown = False


def _handle_signal(sig, frame):
    global _shutdown
    log.info("Received signal %s, shutting down…", sig)
    _shutdown = True


signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)


# ── Loop implementations ───────────────────────────────────────────

def fast_loop():
    """Every 5 min: market snapshots, anomaly detection, stop-loss check."""
    log.info("── fast_loop start ──")
    try:
        # Sync markets (lightweight — upsert only)
        n_markets = sync_markets()

        # LLM 分类新入库的未分类市场
        from analyzer.market_classifier import classify_markets
        n_classified = classify_markets()
        if n_classified:
            log.info("分类 %d 个新市场", n_classified)

        # Price snapshots
        n_snaps = snapshot_prices()

        # Anomaly detection
        anomalies = detect_anomalies()
        for a in anomalies:
            log.info("ANOMALY: %s %s=%.3f on %s",
                     a["type"], "value", a["value"], a["condition_id"][:16])

        # Update virtual positions with latest prices
        from risk.monitor import update_positions
        update_positions()

        # Stop-loss check
        _check_stop_losses()

        log.info("── fast_loop done: %d markets, %d snapshots, %d anomalies ──",
                 n_markets, n_snaps, len(anomalies))
    except Exception as e:
        log.exception("fast_loop error: %s", e)


def medium_loop():
    """Every 30 min: news crawling + Tier 1 scoring."""
    log.info("── medium_loop start ──")
    try:
        # Phase 2: RSS/Reddit crawling + news scoring
        from crawler.aggregator import crawl_all_sources
        from analyzer.news_scorer import score_pending_signals
        n_signals = crawl_all_sources()
        n_scored = score_pending_signals()
        log.info("── medium_loop done: %d signals, %d scored ──", n_signals, n_scored)
    except ImportError:
        log.info("── medium_loop skipped (Phase 2 not yet implemented) ──")
    except Exception as e:
        log.exception("medium_loop error: %s", e)


def slow_loop():
    """Every 4 hours: full analysis pipeline + trade execution."""
    log.info("── slow_loop start ──")
    try:
        # Phase 3: event analysis + strategy
        from analyzer.event_analyzer import analyze_top_opportunities
        from strategy.edge_filter import filter_opportunities
        opportunities = analyze_top_opportunities()
        trades = filter_opportunities(opportunities)

        if config.DRY_RUN:
            from executor.paper import paper_execute
            paper_execute(trades)
        else:
            from executor.clob import execute_trades
            execute_trades(trades)

        log.info("── slow_loop done: %d opportunities, %d trades ──",
                 len(opportunities), len(trades))
    except ImportError:
        log.info("── slow_loop skipped (Phase 3/4 not yet implemented) ──")
    except Exception as e:
        log.exception("slow_loop error: %s", e)


def daily_loop():
    """Daily at 06:00 UTC: portfolio rebalance, P&L report, risk audit."""
    log.info("── daily_loop start ──")
    try:
        from risk.monitor import daily_pnl_snapshot, risk_audit
        daily_pnl_snapshot()
        risk_audit()
        log.info("── daily_loop done ──")
    except ImportError:
        log.info("── daily_loop skipped (Phase 4 not yet implemented) ──")
    except Exception as e:
        log.exception("daily_loop error: %s", e)


def _check_stop_losses():
    """Check positions against stop-loss threshold."""
    from risk.monitor import check_stop_losses
    triggered = check_stop_losses()
    for cid in triggered:
        conn = database.db()
        try:
            pos = conn.execute(
                "SELECT current_price FROM pm_positions WHERE condition_id=?",
                (cid,),
            ).fetchone()
        finally:
            conn.close()
        if not pos:
            continue
        if config.DRY_RUN:
            from executor.paper import paper_close_position
            paper_close_position(cid, pos["current_price"])
        else:
            # Live stop-loss: sell at current market price
            from executor.clob import close_position
            try:
                close_position(cid)
                log.warning("Stop-loss LIVE close for %s", cid[:16])
            except Exception as e:
                log.error("Stop-loss LIVE close failed for %s: %s", cid[:16], e)
                notify.send("stop-loss-fail", f"Stop-loss close failed: {cid[:16]}: {e}")


# ── Main scheduler ──────────────────────────────────────────────────

def run():
    log.info("Polymarket Agent starting (dry_run=%s)", config.DRY_RUN)
    database.init_db()

    last_fast = 0
    last_medium = time.time()    # avoid firing immediately on startup
    last_slow = time.time()      # avoid firing immediately on startup
    last_daily_date = ""

    # Run fast_loop immediately on start
    fast_loop()
    last_fast = time.time()

    while not _shutdown:
        now = time.time()
        utc_now = datetime.now(timezone.utc)

        # Fast loop
        if now - last_fast >= config.FAST_LOOP_INTERVAL:
            fast_loop()
            last_fast = now

        # Medium loop
        if now - last_medium >= config.MEDIUM_LOOP_INTERVAL:
            medium_loop()
            last_medium = now

        # Slow loop
        if now - last_slow >= config.SLOW_LOOP_INTERVAL:
            slow_loop()
            last_slow = now

        # Daily loop
        today = utc_now.strftime("%Y-%m-%d")
        if (utc_now.hour >= config.DAILY_LOOP_HOUR_UTC
                and today != last_daily_date):
            daily_loop()
            last_daily_date = today

        # Sleep with early exit check
        for _ in range(10):
            if _shutdown:
                break
            time.sleep(1)

    log.info("Polymarket Agent stopped")


if __name__ == "__main__":
    run()
