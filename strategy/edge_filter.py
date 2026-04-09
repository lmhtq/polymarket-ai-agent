"""Trade gating — filters opportunities by edge, confidence, liquidity."""

import logging
import time

import config
import db as database
from strategy.kelly import kelly_size

log = logging.getLogger(__name__)


def filter_opportunities(analyses: list[dict]) -> list[dict]:
    """Filter and size trading opportunities. Returns list of actionable trades."""
    trades = []
    positions = database.get_positions()
    current_exposure = sum(p.get("size", 0) * p.get("avg_cost", 0) for p in positions)
    held_markets = {p["condition_id"] for p in positions}

    for a in analyses:
        cid = a["condition_id"]

        # Skip if already holding
        if cid in held_markets:
            log.debug("Skip %s: already holding position", cid[:16])
            continue

        # Skip if in cooldown
        conn = database.db()
        try:
            pos = conn.execute(
                "SELECT cooldown_until FROM pm_positions WHERE condition_id=?",
                (cid,),
            ).fetchone()
            if pos and pos["cooldown_until"] > int(time.time()):
                log.debug("Skip %s: in cooldown", cid[:16])
                continue
        finally:
            conn.close()

        # Gate 1: minimum edge
        if a.get("edge_pct", 0) < config.MIN_EDGE_PCT:
            continue

        # Gate 2: minimum confidence
        if a.get("confidence", 0) < 60:
            continue

        # Gate 3: liquidity check
        conn = database.db()
        try:
            market = conn.execute(
                "SELECT liquidity, end_date, category, question FROM pm_markets WHERE condition_id=?",
                (cid,),
            ).fetchone()
        finally:
            conn.close()

        if not market:
            continue

        if (market["liquidity"] or 0) < config.MIN_LIQUIDITY_USDC:
            continue

        # Gate 4: time to expiry (min and max)
        if market["end_date"]:
            from datetime import datetime
            try:
                end = datetime.fromisoformat(market["end_date"].replace("Z", "+00:00"))
                hours_left = (end.timestamp() - time.time()) / 3600
                if hours_left < config.MIN_TIME_TO_EXPIRY_H:
                    continue
                if hours_left > config.MAX_TIME_TO_EXPIRY_H:
                    log.debug("Skip %s: too far out (%.0fh)", cid[:16], hours_left)
                    continue
            except (ValueError, TypeError):
                pass

        # Gate 5: max markets
        if len(held_markets) + len(trades) >= config.MAX_MARKETS:
            log.info("Max markets reached (%d), stopping", config.MAX_MARKETS)
            break

        # Gate 6: max exposure
        if current_exposure >= config.MAX_EXPOSURE_USDC:
            log.info("Max exposure reached ($%.0f), stopping", current_exposure)
            break

        # Determine direction
        recommended = a.get("recommended", "skip")
        if recommended == "skip":
            continue

        outcome = "YES" if recommended == "buy_yes" else "NO"
        yes_price = a.get("yes_price", 0.5)
        market_price = yes_price if outcome == "YES" else (1 - yes_price)

        # Size with Kelly
        size = kelly_size(a["est_probability"], yes_price, outcome)
        if size < 1.0:  # minimum $1
            continue

        # Check remaining exposure budget
        remaining_budget = config.MAX_EXPOSURE_USDC - current_exposure
        size = min(size, remaining_budget)

        trade = {
            "condition_id": cid,
            "outcome": outcome,
            "price": market_price,
            "size_usdc": size,
            "edge_pct": a["edge_pct"],
            "confidence": a["confidence"],
            "est_probability": a["est_probability"],
        }
        trades.append(trade)
        current_exposure += size

        log.info("TRADE: %s %s @ %.3f size=$%.1f edge=%.1f%% conf=%d",
                 outcome, cid[:16], market_price, size, a["edge_pct"], a["confidence"])

    log.info("Filtered %d → %d actionable trades", len(analyses), len(trades))
    return trades
