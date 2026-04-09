"""Position monitoring, P&L tracking, stop-loss execution."""

import logging
import time
from datetime import datetime, timezone

import config
import db as database

log = logging.getLogger(__name__)


def update_positions() -> None:
    """Update current prices and unrealized P&L for all positions."""
    conn = database.db()
    try:
        positions = conn.execute("SELECT * FROM pm_positions").fetchall()
        now = int(time.time())

        for pos in positions:
            cid = pos["condition_id"]
            # Get latest snapshot price
            snap = conn.execute(
                "SELECT yes_price, no_price FROM pm_snapshots "
                "WHERE condition_id=? ORDER BY ts DESC LIMIT 1",
                (cid,),
            ).fetchone()

            if not snap:
                continue

            current_price = snap["yes_price"] if pos["outcome"] == "YES" else snap["no_price"]
            pnl = (current_price - pos["avg_cost"]) * pos["size"]

            conn.execute(
                "UPDATE pm_positions SET current_price=?, unrealized_pnl=?, updated_at=? "
                "WHERE condition_id=?",
                (current_price, pnl, now, cid),
            )
        conn.commit()
    finally:
        conn.close()


def check_stop_losses() -> list[str]:
    """Check positions against stop-loss. Returns list of triggered condition_ids."""
    triggered = []
    conn = database.db()
    try:
        positions = conn.execute(
            "SELECT * FROM pm_positions WHERE current_price IS NOT NULL"
        ).fetchall()

        now = int(time.time())
        for pos in positions:
            if pos["avg_cost"] <= 0:
                continue

            loss_pct = (pos["avg_cost"] - pos["current_price"]) / pos["avg_cost"] * 100
            if loss_pct >= config.STOP_LOSS_PCT:
                cid = pos["condition_id"]
                log.warning("STOP-LOSS: %s loss=%.1f%% (threshold=%d%%)",
                            cid[:16], loss_pct, config.STOP_LOSS_PCT)
                triggered.append(cid)

                # Set cooldown
                conn.execute(
                    "UPDATE pm_positions SET cooldown_until=? WHERE condition_id=?",
                    (now + config.COOLDOWN_SECONDS, cid),
                )

        conn.commit()
    finally:
        conn.close()

    return triggered


def daily_pnl_snapshot() -> None:
    """Record daily P&L snapshot."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    update_positions()

    conn = database.db()
    try:
        # Calculate realized P&L from today's filled trades
        today_start = int(datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0).timestamp())

        trades_row = conn.execute(
            """SELECT COALESCE(SUM(
                CASE WHEN side='SELL' THEN size_usdc ELSE -size_usdc END
               ), 0) as realized
               FROM pm_trades WHERE status='filled' AND filled_at >= ?""",
            (today_start,),
        ).fetchone()
        realized = trades_row["realized"] if trades_row else 0

        # Unrealized P&L from positions
        positions = conn.execute(
            "SELECT COALESCE(SUM(unrealized_pnl), 0) as total FROM pm_positions"
        ).fetchone()
        unrealized = positions["total"] if positions else 0

        # Trade count
        trade_count = conn.execute(
            "SELECT COUNT(*) as cnt FROM pm_trades WHERE created_at >= ?",
            (today_start,),
        ).fetchone()["cnt"]

        # Total exposure
        exposure_row = conn.execute(
            "SELECT COALESCE(SUM(size * avg_cost), 0) as exp FROM pm_positions"
        ).fetchone()
        exposure = exposure_row["exp"]

        now = int(time.time())
        conn.execute(
            """INSERT INTO pm_daily_pnl
               (date, realized_pnl, unrealized_pnl, total_pnl, num_trades, exposure, created_at)
               VALUES (?,?,?,?,?,?,?)
               ON CONFLICT(date) DO UPDATE SET
                 realized_pnl=excluded.realized_pnl,
                 unrealized_pnl=excluded.unrealized_pnl,
                 total_pnl=excluded.total_pnl,
                 num_trades=excluded.num_trades,
                 exposure=excluded.exposure""",
            (today, realized, unrealized, realized + unrealized,
             trade_count, exposure, now),
        )
        conn.commit()
        log.info("Daily P&L: realized=$%.2f unrealized=$%.2f trades=%d exposure=$%.0f",
                 realized, unrealized, trade_count, exposure)
    finally:
        conn.close()


def risk_audit() -> list[str]:
    """Run daily risk audit. Returns list of warnings."""
    warnings = []
    positions = database.get_positions()

    if len(positions) > config.MAX_MARKETS:
        warnings.append(f"Too many positions: {len(positions)}")

    exposure = sum(p.get("size", 0) * p.get("avg_cost", 0) for p in positions)
    if exposure > config.MAX_EXPOSURE_USDC:
        warnings.append(f"Exposure over limit: ${exposure:.0f}")

    for w in warnings:
        log.warning("RISK AUDIT: %s", w)

    if not warnings:
        log.info("Risk audit passed: %d positions, $%.0f exposure",
                 len(positions), exposure)

    return warnings
