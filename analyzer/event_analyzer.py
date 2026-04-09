"""Tier 2/3 LLM — probability estimation and edge detection."""

import json
import logging
import time

import db as database
import llm
import config

log = logging.getLogger(__name__)

ANALYSIS_PROMPT = """\
You are an expert prediction market analyst. Estimate the TRUE probability of the following market outcome.

Market question: {question}
Current YES price (market-implied probability): {yes_price:.1%}
Current NO price: {no_price:.1%}
Market volume: ${volume:,.0f}
Market liquidity: ${liquidity:,.0f}

Related news signals:
{signals_text}

Instructions:
1. Analyze the question and all available evidence
2. Estimate the true probability independently of the current market price
3. Assess your confidence in this estimate
4. Identify the key factors driving your estimate

Output JSON only:
{{
  "estimated_probability": <0.0 to 1.0>,
  "confidence": <0-100 integer>,
  "reasoning": "<2-3 sentence explanation>",
  "key_factors": ["factor1", "factor2"],
  "recommended": "<buy_yes|buy_no|skip>"
}}

Rules:
- Be calibrated: if you say 70%, it should happen ~70% of the time
- confidence 80+: strong evidence, clear thesis
- confidence 50-79: moderate evidence, some uncertainty
- confidence <50: insufficient evidence, recommend skip
- recommended=skip if |estimated_probability - yes_price| < 0.05 or confidence < 50
"""


def _format_signals(signals: list[dict]) -> str:
    if not signals:
        return "(no related news signals)"
    lines = []
    for s in signals[:10]:
        rel = s.get("relevance", 0)
        lines.append(f"- [{rel}/100] {s['title']}")
        if s.get("body"):
            lines.append(f"  {s['body'][:200]}")
    return "\n".join(lines)


def analyze_market(market: dict, signals: list[dict]) -> dict | None:
    """Analyze a single market with Tier 2 LLM. Returns analysis dict or None."""
    prices_str = market.get("outcome_prices", "")
    if not prices_str:
        return None

    from crawler.polymarket import _parse_prices
    prices = _parse_prices(prices_str)
    if len(prices) < 2:
        return None

    yes_price = prices[0]
    no_price = prices[1]

    prompt = ANALYSIS_PROMPT.format(
        question=market["question"],
        yes_price=yes_price,
        no_price=no_price,
        volume=market.get("volume", 0),
        liquidity=market.get("liquidity", 0),
        signals_text=_format_signals(signals),
    )

    # Start with Tier 2
    tier = 2
    try:
        result = llm.chat_json(
            tier=tier,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            timeout_s=90,
        )
    except Exception as e:
        log.warning("Tier %d analysis failed for %s: %s",
                    tier, market["condition_id"][:16], e)
        return None

    est_prob = max(0.0, min(1.0, result.get("estimated_probability", 0.5)))
    confidence = max(0, min(100, int(result.get("confidence", 0))))
    edge_pct = abs(est_prob - yes_price) * 100

    # Upgrade to Tier 3 for high-edge, high-confidence opportunities
    if edge_pct > 10 and confidence > 80:
        log.info("Upgrading to Tier 3 for %s (edge=%.1f%%, conf=%d)",
                 market["condition_id"][:16], edge_pct, confidence)
        try:
            result_t3 = llm.chat_json(
                tier=3,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                timeout_s=120,
            )
            result = result_t3
            tier = 3
            est_prob = max(0.0, min(1.0, result.get("estimated_probability", est_prob)))
            confidence = max(0, min(100, int(result.get("confidence", confidence))))
            edge_pct = abs(est_prob - yes_price) * 100
        except Exception as e:
            log.warning("Tier 3 upgrade failed, using Tier 2 result: %s", e)

    # Determine recommended action
    recommended = result.get("recommended", "skip")
    if recommended == "skip" and edge_pct >= config.MIN_EDGE_PCT and confidence >= 60:
        recommended = "buy_yes" if est_prob > yes_price else "buy_no"

    analysis = {
        "condition_id": market["condition_id"],
        "llm_tier": tier,
        "est_probability": est_prob,
        "confidence": confidence,
        "reasoning": result.get("reasoning", ""),
        "edge_pct": edge_pct,
        "recommended": recommended,
        "yes_price": yes_price,
    }

    # Persist to DB
    conn = database.db()
    try:
        conn.execute(
            """INSERT INTO pm_analyses
               (condition_id, signal_ids, llm_tier, est_probability, confidence,
                reasoning, edge_pct, recommended, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                market["condition_id"],
                ",".join(str(s.get("id", "")) for s in signals[:10]),
                tier, est_prob, confidence,
                result.get("reasoning", ""),
                edge_pct, recommended, int(time.time()),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return analysis


def analyze_top_opportunities(max_markets: int = 20) -> list[dict]:
    """Analyze markets that have relevant signals. Returns list of analyses."""
    conn = database.db()
    try:
        # Find markets with high-relevance signals from the last 24h
        cutoff = int(time.time()) - 86400
        market_ids = conn.execute(
            """SELECT DISTINCT s.matched_market FROM pm_signals s
               JOIN pm_markets m ON m.condition_id = s.matched_market
               WHERE s.matched_market IS NOT NULL
                 AND s.relevance >= 40
                 AND s.scored_at > ?
                 AND m.tradeable = 1
               ORDER BY s.relevance DESC
               LIMIT ?""",
            (cutoff, max_markets),
        ).fetchall()

        # 只对可交易市场做异常检测
        from crawler.polymarket import detect_anomalies
        tradeable_ids = {
            r["condition_id"]
            for r in conn.execute(
                "SELECT condition_id FROM pm_markets WHERE tradeable=1"
            ).fetchall()
        }
        anomaly_ids = [
            a["condition_id"] for a in detect_anomalies()
            if a["condition_id"] in tradeable_ids
        ]

        all_cids = list(set(
            [r["matched_market"] for r in market_ids] + anomaly_ids
        ))[:max_markets]

    finally:
        conn.close()

    if not all_cids:
        log.info("No markets to analyze")
        return []

    results = []
    for cid in all_cids:
        conn = database.db()
        try:
            market_row = conn.execute(
                "SELECT * FROM pm_markets WHERE condition_id=? AND active=1",
                (cid,),
            ).fetchone()
            if not market_row:
                continue
            market = dict(market_row)

            signals = [dict(r) for r in conn.execute(
                "SELECT * FROM pm_signals WHERE matched_market=? AND relevance>=30 "
                "ORDER BY relevance DESC LIMIT 10",
                (cid,),
            ).fetchall()]
        finally:
            conn.close()

        analysis = analyze_market(market, signals)
        if analysis:
            results.append(analysis)

    log.info("Analyzed %d markets, %d opportunities found",
             len(all_cids), len(results))
    return results
