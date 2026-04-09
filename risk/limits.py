"""Risk limits — position size, exposure, drawdown checks."""

import logging
import time

import config
import db as database

log = logging.getLogger(__name__)


def check_position_limit(condition_id: str, proposed_size: float) -> bool:
    """Check if a proposed trade fits within position limits."""
    conn = database.db()
    try:
        existing = conn.execute(
            "SELECT size, avg_cost FROM pm_positions WHERE condition_id=?",
            (condition_id,),
        ).fetchone()
    finally:
        conn.close()

    current = existing["size"] * existing["avg_cost"] if existing else 0
    if current + proposed_size > config.MAX_POSITION_USDC:
        log.warning("Position limit: %s would be $%.0f (max $%d)",
                     condition_id[:16], current + proposed_size, config.MAX_POSITION_USDC)
        return False
    return True


def check_total_exposure() -> tuple[bool, float]:
    """Check total portfolio exposure. Returns (ok, current_exposure)."""
    positions = database.get_positions()
    exposure = sum(p.get("size", 0) * p.get("avg_cost", 0) for p in positions)
    ok = exposure <= config.MAX_EXPOSURE_USDC
    if not ok:
        log.warning("Total exposure $%.0f exceeds max $%d",
                     exposure, config.MAX_EXPOSURE_USDC)
    return ok, exposure


def check_cooldown(condition_id: str) -> bool:
    """Check if a market is in cooldown after stop-loss."""
    conn = database.db()
    try:
        row = conn.execute(
            "SELECT cooldown_until FROM pm_positions WHERE condition_id=?",
            (condition_id,),
        ).fetchone()
    finally:
        conn.close()

    if row and row["cooldown_until"] > int(time.time()):
        remaining = row["cooldown_until"] - int(time.time())
        log.info("Market %s in cooldown for %d more seconds",
                 condition_id[:16], remaining)
        return False
    return True


def pre_trade_checks(condition_id: str, size_usdc: float) -> bool:
    """Run all pre-trade risk checks. Returns True if trade is allowed."""
    if not check_cooldown(condition_id):
        return False
    if not check_position_limit(condition_id, size_usdc):
        return False
    ok, _ = check_total_exposure()
    if not ok:
        return False
    return True
