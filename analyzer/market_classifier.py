"""Tier 0 LLM — 批量市场分类（可交易 vs 跳过）。"""

import json
import logging

import db as database
import llm

log = logging.getLogger(__name__)

CLASSIFY_PROMPT = """\
You are a prediction market filter. Classify each market question as tradeable or not.

TRADEABLE (you can have an analytical edge):
- Politics & elections, government policy, regulation, legislation
- Crypto: prices, adoption, protocol events, regulation
- Economics: interest rates, inflation, GDP, central bank decisions, company earnings
- Geopolitics: international relations, wars, treaties, sanctions
- Tech milestones: AI releases, product launches, company acquisitions
- Financial markets: stock indices, commodities, currencies

NOT TRADEABLE (outcome is too random or sports-specific):
- Sports match/game/championship outcomes (NBA, NFL, MLB, NHL, soccer, tennis, golf, MMA, UFC, F1, Olympics, etc.)
- Entertainment awards (Oscars, Grammys, Emmys, Golden Globes)
- Celebrity personal events, reality TV outcomes
- Weather or purely luck-based events

Markets to classify:
{markets_text}

Output a JSON array only, exactly {count} objects in the same order as the input:
[{{"tradeable": true_or_false, "category": "politics|crypto|economics|tech|sports|entertainment|other"}}]
"""


def classify_markets(batch_size: int = 20) -> int:
    """Tier 0 LLM 批量分类未分类市场。返回已分类数量。"""
    markets = database.get_unclassified_markets(limit=batch_size)
    if not markets:
        return 0

    lines = []
    for i, m in enumerate(markets, 1):
        cat = f" [category: {m['category']}]" if m.get("category") else ""
        lines.append(f"{i}. \"{m['question']}\"{cat}")
    markets_text = "\n".join(lines)

    prompt = CLASSIFY_PROMPT.format(
        markets_text=markets_text,
        count=len(markets),
    )

    try:
        raw = llm.chat(
            tier=0,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            timeout_s=60,
        )
        # 提取 JSON 数组
        s = raw.strip()
        if s.startswith("```"):
            import re
            s = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", s)
            s = re.sub(r"\s*```\s*$", "", s).strip()
        start = s.find("[")
        end = s.rfind("]")
        if start == -1 or end == -1:
            raise ValueError("no JSON array found")
        results = json.loads(s[start:end + 1])
    except Exception as e:
        log.warning("市场分类批次失败: %s", e)
        return 0

    if not isinstance(results, list):
        log.warning("分类结果不是数组")
        return 0

    classified = 0
    for i, r in enumerate(results):
        if i >= len(markets):
            break
        tradeable = 1 if r.get("tradeable", False) else 0
        category = r.get("category", "")
        cid = markets[i]["condition_id"]
        database.mark_market_tradeable(cid, tradeable)
        log.debug("分类 %s: tradeable=%d category=%s", cid[:16], tradeable, category)
        classified += 1

    skipped = sum(1 for r in results[:len(markets)] if not r.get("tradeable", True))
    log.info("分类 %d 个市场：%d 可交易，%d 跳过",
             classified, classified - skipped, skipped)
    return classified
