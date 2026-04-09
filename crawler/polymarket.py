"""Polymarket market data crawler — Gamma API + CLOB midpoint."""

import json
import logging
import time

import requests

import config
import db as database

log = logging.getLogger(__name__)

GAMMA_MARKETS_URL = f"{config.GAMMA_API_BASE}/markets"
GAMMA_EVENTS_URL = f"{config.GAMMA_API_BASE}/events"


def fetch_active_markets(limit: int = 100, min_volume: float = 1000) -> list[dict]:
    """Fetch active markets from Gamma API."""
    markets = []
    offset = 0
    while offset < 500:  # safety cap
        params = {
            "limit": min(limit, 100),
            "offset": offset,
            "active": "true",
            "closed": "false",
            "order": "volume24hr",
            "ascending": "false",
        }
        try:
            resp = requests.get(GAMMA_MARKETS_URL, params=params, timeout=15)
            resp.raise_for_status()
            batch = resp.json()
        except Exception as e:
            log.error("Gamma API fetch failed (offset=%d): %s", offset, e)
            break

        if not batch:
            break

        for m in batch:
            vol = float(m.get("volume", 0) or 0)
            if vol < min_volume:
                continue

            tokens_raw = m.get("clobTokenIds", "")
            if isinstance(tokens_raw, list):
                tokens_str = json.dumps(tokens_raw)
            else:
                tokens_str = str(tokens_raw)

            outcome_prices_raw = m.get("outcomePrices", "")
            if isinstance(outcome_prices_raw, list):
                outcome_prices = ",".join(str(p) for p in outcome_prices_raw)
            elif isinstance(outcome_prices_raw, str) and outcome_prices_raw.startswith("["):
                try:
                    parsed = json.loads(outcome_prices_raw)
                    outcome_prices = ",".join(str(p) for p in parsed)
                except (json.JSONDecodeError, TypeError):
                    outcome_prices = outcome_prices_raw
            else:
                outcome_prices = str(outcome_prices_raw)

            market = {
                "condition_id": m.get("conditionId", m.get("condition_id", "")),
                "question": m.get("question", ""),
                "slug": m.get("slug", ""),
                "category": m.get("category", ""),
                "end_date": m.get("endDate", m.get("end_date", "")),
                "active": m.get("active", True),
                "tokens": tokens_str,
                "outcome_prices": outcome_prices,
                "volume": vol,
                "liquidity": float(m.get("liquidity", 0) or 0),
            }
            if market["condition_id"]:
                markets.append(market)

        if len(batch) < limit:
            break
        offset += limit
        time.sleep(0.5)  # rate limit

    return markets


def sync_markets() -> int:
    """Fetch and upsert active markets. Returns count."""
    markets = fetch_active_markets()
    for m in markets:
        database.upsert_market(m)
    log.info("Synced %d active markets", len(markets))
    return len(markets)


def _parse_prices(prices_str: str) -> list[float]:
    """Parse outcome prices from either '0.5,0.5' or '["0.5","0.5"]' format."""
    if not prices_str:
        return []
    s = prices_str.strip()
    if s.startswith("["):
        try:
            return [float(x) for x in json.loads(s)]
        except (json.JSONDecodeError, TypeError, ValueError):
            return []
    return [float(p) for p in s.split(",") if p.strip()]


def snapshot_prices(markets: list[dict] | None = None) -> int:
    """Take price snapshots for tracked markets."""
    if markets is None:
        markets = database.get_active_markets(min_liquidity=config.MIN_LIQUIDITY_USDC)

    count = 0
    for m in markets:
        try:
            prices = _parse_prices(m.get("outcome_prices", ""))
            if len(prices) < 2:
                continue

            yes_price = prices[0]
            no_price = prices[1]
            spread = abs(1.0 - yes_price - no_price)

            database.insert_snapshot(
                condition_id=m["condition_id"],
                yes_price=yes_price,
                no_price=no_price,
                volume_24h=m.get("volume", 0),
                liquidity=m.get("liquidity", 0),
                spread=spread,
            )
            count += 1
        except Exception as e:
            log.warning("Snapshot failed for %s: %s", m.get("condition_id", "?"), e)
            continue

    log.info("Recorded %d price snapshots", count)
    return count


def detect_anomalies(lookback_snapshots: int = 12) -> list[dict]:
    """Detect volume surges (>2x rolling mean) and large price moves (>5%)."""
    conn = database.db()
    try:
        markets = conn.execute(
            "SELECT DISTINCT condition_id FROM pm_snapshots ORDER BY ts DESC LIMIT 500"
        ).fetchall()

        anomalies = []
        for row in markets:
            cid = row["condition_id"]
            snaps = conn.execute(
                "SELECT yes_price, volume_24h FROM pm_snapshots "
                "WHERE condition_id=? ORDER BY ts DESC LIMIT ?",
                (cid, lookback_snapshots),
            ).fetchall()

            if len(snaps) < 3:
                continue

            latest = snaps[0]
            prev = snaps[1]

            # Price move detection
            price_move = abs(latest["yes_price"] - prev["yes_price"])
            if price_move > 0.05:
                anomalies.append({
                    "condition_id": cid,
                    "type": "price_move",
                    "value": price_move,
                    "current_price": latest["yes_price"],
                })

            # Volume surge detection
            volumes = [s["volume_24h"] for s in snaps if s["volume_24h"]]
            if len(volumes) >= 3:
                avg_vol = sum(volumes[1:]) / len(volumes[1:])
                if avg_vol > 0 and volumes[0] > avg_vol * 2:
                    anomalies.append({
                        "condition_id": cid,
                        "type": "volume_surge",
                        "value": volumes[0] / avg_vol,
                        "current_volume": volumes[0],
                    })

        if anomalies:
            log.info("Detected %d anomalies", len(anomalies))
        return anomalies
    finally:
        conn.close()
