"""Kelly criterion position sizing."""

import config


def kelly_size(est_prob: float, market_price: float, outcome: str) -> float:
    """Calculate fractional Kelly bet size in USDC.

    Args:
        est_prob: Our estimated probability of YES outcome (0-1)
        market_price: Current market price of the token we'd buy (0-1)
        outcome: "YES" or "NO"
    Returns:
        Position size in USDC (0 if no edge)
    """
    if outcome == "YES":
        p = est_prob
        odds = (1.0 / market_price) - 1.0 if market_price > 0 else 0
    else:
        p = 1.0 - est_prob
        odds = (1.0 / (1.0 - market_price)) - 1.0 if market_price < 1 else 0

    if odds <= 0:
        return 0.0

    # Kelly fraction: f* = (bp - q) / b
    # b = odds (net odds received on the bet)
    # p = probability of winning
    # q = 1 - p = probability of losing
    q = 1.0 - p
    kelly_f = (odds * p - q) / odds

    if kelly_f <= 0:
        return 0.0

    # Apply fractional Kelly
    size = kelly_f * config.KELLY_FRACTION * config.MAX_EXPOSURE_USDC

    # Cap at per-market max
    size = min(size, config.MAX_POSITION_USDC)

    return round(size, 2)
