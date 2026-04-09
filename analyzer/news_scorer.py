"""Tier 1 LLM — news relevance scoring and market matching."""

import json
import logging
import time

import db as database
import llm

log = logging.getLogger(__name__)

SCORE_PROMPT = """\
You are a prediction market analyst. Given a news headline and summary, assess its relevance to prediction markets (politics, crypto, sports, world events).

Output JSON only:
{{"relevance": <0-100 integer>, "category": "<politics|crypto|sports|world|economics|tech|other>", "keywords": ["keyword1", "keyword2"], "market_hint": "<brief description of what prediction market this could affect, or empty string>"}}

Rules:
- relevance 80+: directly affects an active prediction market outcome
- relevance 50-79: moderately relevant, could shift odds
- relevance 20-49: tangentially related
- relevance 0-19: not relevant to prediction markets

News:
Title: {title}
Summary: {summary}
"""


def score_signal(signal: dict) -> dict | None:
    """Score a single signal using Tier 0 LLM. Returns parsed result or None."""
    title = signal.get("title", "")
    body = signal.get("body", "")[:1000]  # truncate for cost

    prompt = SCORE_PROMPT.format(title=title, summary=body)
    try:
        result = llm.chat_json(
            tier=0,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            timeout_s=30,
        )
        return result
    except Exception as e:
        log.warning("Score signal failed for '%s': %s", title[:60], e)
        return None


def match_to_market(signal: dict, score_result: dict) -> str | None:
    """Try to match a scored signal to an active market by keywords."""
    if score_result.get("relevance", 0) < 30:
        return None

    keywords = score_result.get("keywords", [])
    hint = score_result.get("market_hint", "")
    if not keywords and not hint:
        return None

    # Simple keyword matching against market questions
    markets = database.get_active_markets(min_liquidity=500, tradeable_only=True)
    best_match = None
    best_score = 0

    search_terms = [k.lower() for k in keywords]
    if hint:
        search_terms.extend(hint.lower().split())

    for m in markets:
        question = m["question"].lower()
        match_count = sum(1 for term in search_terms if term in question)
        if match_count > best_score:
            best_score = match_count
            best_match = m["condition_id"]

    return best_match if best_score >= 2 else None


def score_pending_signals(batch_size: int = 50) -> int:
    """Score unscored signals. Returns count scored."""
    conn = database.db()
    try:
        rows = conn.execute(
            "SELECT * FROM pm_signals WHERE scored_at IS NULL "
            "ORDER BY published_at DESC LIMIT ?",
            (batch_size,),
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return 0

    scored = 0
    for row in rows:
        signal = dict(row)
        result = score_signal(signal)
        if result is None:
            continue

        relevance = result.get("relevance", 0)
        matched_market = match_to_market(signal, result)

        conn = database.db()
        try:
            conn.execute(
                "UPDATE pm_signals SET relevance=?, matched_market=?, scored_at=? "
                "WHERE id=?",
                (relevance, matched_market, int(time.time()), signal["id"]),
            )
            conn.commit()
        finally:
            conn.close()

        scored += 1

    log.info("Scored %d/%d pending signals", scored, len(rows))
    return scored
