"""Paper trading — simulate trades in DRY_RUN mode with virtual positions."""

import logging
import time

import config
import db as database

log = logging.getLogger(__name__)


def paper_execute(trades: list[dict]) -> int:
    """Simulate trade execution: write to pm_trades + pm_positions as if filled."""
    executed = 0
    now = int(time.time())

    for t in trades:
        cid = t["condition_id"]
        outcome = t["outcome"]
        price = t["price"]
        size_usdc = t["size_usdc"]
        num_shares = size_usdc / price if price > 0 else 0

        conn = database.db()
        try:
            # Record trade as filled
            conn.execute(
                """INSERT INTO pm_trades
                   (condition_id, token_id, side, outcome, price, size_usdc,
                    order_id, status, analysis_id, created_at, filled_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (cid, "paper", "BUY", outcome, price, size_usdc,
                 f"paper-{now}-{executed}", "filled", None, now, now),
            )

            # Upsert position
            existing = conn.execute(
                "SELECT size, avg_cost FROM pm_positions WHERE condition_id=?",
                (cid,),
            ).fetchone()

            if existing:
                old_size = existing["size"]
                old_cost = existing["avg_cost"]
                new_size = old_size + num_shares
                new_avg = (old_size * old_cost + num_shares * price) / new_size if new_size > 0 else price
                conn.execute(
                    """UPDATE pm_positions
                       SET size=?, avg_cost=?, current_price=?, updated_at=?
                       WHERE condition_id=?""",
                    (new_size, new_avg, price, now, cid),
                )
            else:
                conn.execute(
                    """INSERT INTO pm_positions
                       (condition_id, outcome, size, avg_cost, current_price,
                        unrealized_pnl, stop_loss_price, cooldown_until, opened_at, updated_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (cid, outcome, num_shares, price, price,
                     0.0, price * (1 - config.STOP_LOSS_PCT / 100), 0, now, now),
                )

            conn.commit()
            executed += 1
            log.info("PAPER TRADE: %s %s @ %.3f qty=%.1f size=$%.1f edge=%.1f%%",
                     outcome, cid[:16], price, num_shares,
                     size_usdc, t.get("edge_pct", 0))
        except Exception as e:
            log.error("Paper trade failed for %s: %s", cid[:16], e)
        finally:
            conn.close()

    log.info("Paper executed %d/%d trades", executed, len(trades))
    return executed


def paper_close_position(condition_id: str, current_price: float) -> None:
    """Close a paper position (for stop-loss or market resolution)."""
    now = int(time.time())
    conn = database.db()
    try:
        pos = conn.execute(
            "SELECT * FROM pm_positions WHERE condition_id=?",
            (condition_id,),
        ).fetchone()
        if not pos:
            return

        realized_pnl = (current_price - pos["avg_cost"]) * pos["size"]

        # Record sell trade
        conn.execute(
            """INSERT INTO pm_trades
               (condition_id, token_id, side, outcome, price, size_usdc,
                order_id, status, created_at, filled_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (condition_id, "paper", "SELL", pos["outcome"],
             current_price, pos["size"] * current_price,
             f"paper-close-{now}", "filled", now, now),
        )

        # Remove position
        conn.execute("DELETE FROM pm_positions WHERE condition_id=?",
                     (condition_id,))
        conn.commit()

        log.info("PAPER CLOSE: %s pnl=$%.2f", condition_id[:16], realized_pnl)
    finally:
        conn.close()
