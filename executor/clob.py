"""Polymarket CLOB order execution via py-clob-client."""

import json
import logging
import time

from py_clob_client.client import ClobClient
from py_clob_client.clob_types import OrderArgs, OrderType
from py_clob_client.order_builder.constants import BUY, SELL

import config
import db as database
from executor.allowance import ensure_allowances

log = logging.getLogger(__name__)

_client: ClobClient | None = None


def get_client() -> ClobClient:
    """Get or create CLOB client with derived API credentials."""
    global _client
    if _client is not None:
        return _client

    if not config.POLYMARKET_PRIVATE_KEY:
        raise RuntimeError("POLYMARKET_PRIVATE_KEY not set")

    client = ClobClient(
        config.CLOB_API_BASE,
        key=config.POLYMARKET_PRIVATE_KEY,
        chain_id=config.CHAIN_ID,
    )

    # Derive API credentials from private key
    creds = client.create_or_derive_api_creds()
    client.set_api_creds(creds)
    log.info("CLOB client initialized, API key derived")

    # Ensure token allowances
    ensure_allowances(client)

    _client = client
    return client


def get_token_id(condition_id: str, outcome: str) -> str | None:
    """Get token ID for a market outcome from DB."""
    conn = database.db()
    try:
        row = conn.execute(
            "SELECT tokens FROM pm_markets WHERE condition_id=?",
            (condition_id,),
        ).fetchone()
    finally:
        conn.close()

    if not row or not row["tokens"]:
        return None

    try:
        tokens = json.loads(row["tokens"])
        if isinstance(tokens, list) and len(tokens) >= 2:
            return tokens[0] if outcome == "YES" else tokens[1]
    except (json.JSONDecodeError, IndexError):
        pass
    return None


def place_limit_order(
    condition_id: str,
    token_id: str,
    outcome: str,
    price: float,
    size_usdc: float,
    analysis_id: int | None = None,
) -> dict | None:
    """Place a limit buy order. Returns order info or None on failure."""
    client = get_client()

    # Calculate number of shares: size_usdc / price
    num_shares = size_usdc / price if price > 0 else 0
    if num_shares < 1:
        log.warning("Order too small: %.2f shares for $%.2f", num_shares, size_usdc)
        return None

    now = int(time.time())

    # Record trade attempt
    conn = database.db()
    try:
        cur = conn.execute(
            """INSERT INTO pm_trades
               (condition_id, token_id, side, outcome, price, size_usdc,
                status, analysis_id, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (condition_id, token_id, "BUY", outcome, price, size_usdc,
             "pending", analysis_id, now),
        )
        conn.commit()
        trade_id = cur.lastrowid
    finally:
        conn.close()

    try:
        order_args = OrderArgs(
            price=price,
            size=round(num_shares, 2),
            side=BUY,
            token_id=token_id,
        )

        signed_order = client.create_order(order_args)
        resp = client.post_order(signed_order, OrderType.GTC)

        order_id = resp.get("orderID", "") if isinstance(resp, dict) else str(resp)
        log.info("Order placed: %s %s @ %.3f qty=%.2f order=%s",
                 outcome, condition_id[:16], price, num_shares, order_id)

        # Update trade record
        conn = database.db()
        try:
            conn.execute(
                "UPDATE pm_trades SET order_id=?, status='submitted' WHERE id=?",
                (order_id, trade_id),
            )
            conn.commit()
        finally:
            conn.close()

        return {"trade_id": trade_id, "order_id": order_id, "shares": num_shares}

    except Exception as e:
        log.error("Order failed for %s: %s", condition_id[:16], e)
        conn = database.db()
        try:
            conn.execute(
                "UPDATE pm_trades SET status='failed' WHERE id=?",
                (trade_id,),
            )
            conn.commit()
        finally:
            conn.close()
        return None


def close_position(condition_id: str) -> dict | None:
    """Sell all shares for a position to close it. Used for stop-loss."""
    client = get_client()

    conn = database.db()
    try:
        pos = conn.execute(
            "SELECT token_id, outcome, shares FROM pm_positions WHERE condition_id=? AND status='open'",
            (condition_id,),
        ).fetchone()
    finally:
        conn.close()

    if not pos or pos["shares"] <= 0:
        log.warning("No open position to close for %s", condition_id[:16])
        return None

    try:
        order_args = OrderArgs(
            price=0.01,  # market sell — accept any price
            size=round(pos["shares"], 2),
            side=SELL,
            token_id=pos["token_id"],
        )
        signed_order = client.create_order(order_args)
        resp = client.post_order(signed_order, OrderType.GTC)
        order_id = resp.get("orderID", "") if isinstance(resp, dict) else str(resp)
        log.info("Stop-loss SELL: %s shares=%.2f order=%s",
                 condition_id[:16], pos["shares"], order_id)
        return {"order_id": order_id, "shares": pos["shares"]}
    except Exception as e:
        log.error("Stop-loss sell failed for %s: %s", condition_id[:16], e)
        raise


def execute_trades(trades: list[dict]) -> list[dict]:
    """Execute a batch of trade decisions. Returns list of results."""
    from risk.limits import pre_trade_checks

    results = []
    for t in trades:
        cid = t["condition_id"]
        outcome = t["outcome"]

        if not pre_trade_checks(cid, t["size_usdc"]):
            log.warning("Pre-trade checks failed for %s, skipping", cid[:16])
            continue

        token_id = get_token_id(cid, outcome)

        if not token_id:
            log.warning("No token_id for %s %s, skipping", cid[:16], outcome)
            continue

        result = place_limit_order(
            condition_id=cid,
            token_id=token_id,
            outcome=outcome,
            price=t["price"],
            size_usdc=t["size_usdc"],
        )
        if result:
            results.append(result)

        time.sleep(1)  # rate limit between orders

    log.info("Executed %d/%d trades", len(results), len(trades))
    return results
