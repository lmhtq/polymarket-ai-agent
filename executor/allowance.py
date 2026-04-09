"""USDC + CTF token allowance management for Polymarket."""

import logging

from py_clob_client.client import ClobClient

import config

log = logging.getLogger(__name__)

# Polymarket contract addresses on Polygon
USDC_ADDRESS = "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174"
CTF_ADDRESS = "0x4D97DCd97eC945f40cF65F87097ACe5EA0476045"
EXCHANGE_ADDRESS = "0x4bFb41d5B3570DeFd03C39a9A4D8dE6Bd8B8982E"


def ensure_allowances(client: ClobClient) -> None:
    """Check and set token allowances if needed.

    The py-clob-client handles most of this internally, but we log the state
    for monitoring purposes.
    """
    try:
        # py-clob-client >= 0.17 handles allowances via set_allowances()
        client.set_allowances()
        log.info("Token allowances set successfully")
    except Exception as e:
        log.error("Failed to set allowances: %s", e)
        raise
