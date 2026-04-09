"""Portfolio-level constraints and rebalancing."""

import logging

import config
import db as database

log = logging.getLogger(__name__)


def portfolio_summary() -> dict:
    """Calculate portfolio summary metrics."""
    positions = database.get_positions()
    total_cost = 0.0
    total_value = 0.0
    total_unrealized = 0.0

    for p in positions:
        cost = p.get("size", 0) * p.get("avg_cost", 0)
        value = p.get("size", 0) * (p.get("current_price") or p.get("avg_cost", 0))
        total_cost += cost
        total_value += value
        total_unrealized += p.get("unrealized_pnl", 0)

    return {
        "num_positions": len(positions),
        "total_exposure": total_cost,
        "total_value": total_value,
        "unrealized_pnl": total_unrealized,
        "available_budget": max(0, config.MAX_EXPOSURE_USDC - total_cost),
    }


def check_constraints() -> list[str]:
    """Check portfolio-level constraints. Returns list of violations."""
    violations = []
    summary = portfolio_summary()

    if summary["num_positions"] > config.MAX_MARKETS:
        violations.append(
            f"Too many positions: {summary['num_positions']} > {config.MAX_MARKETS}")

    if summary["total_exposure"] > config.MAX_EXPOSURE_USDC * 1.05:  # 5% buffer
        violations.append(
            f"Exposure too high: ${summary['total_exposure']:.0f} > ${config.MAX_EXPOSURE_USDC}")

    return violations
