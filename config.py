"""Polymarket Agent — configuration & credentials."""

import os

# ── Polymarket ──────────────────────────────────────────────────────
POLYMARKET_PRIVATE_KEY: str = os.environ.get("POLYMARKET_PRIVATE_KEY", "")
CHAIN_ID = 137  # Polygon mainnet

# ── LLM API keys (OpenAI-compatible endpoints) ─────────────────────
MIMO_API_KEY: str = os.environ.get("MIMO_API_KEY", "")
MINIMAX_API_KEY: str = os.environ.get("MINIMAX_API_KEY", "")
ARK_API_KEY: str = os.environ.get("ARK_API_KEY", "")
GPTSAPI_API_KEY: str = os.environ.get("GPTSAPI_API_KEY", "")

# ── Trading parameters ─────────────────────────────────────────────
MAX_POSITION_USDC = 50        # per-market cap
MAX_EXPOSURE_USDC = 200       # total portfolio cap
MAX_MARKETS = 10              # max simultaneous positions
MIN_EDGE_PCT = 5              # minimum edge to enter (%)
KELLY_FRACTION = 0.25         # fractional Kelly
STOP_LOSS_PCT = 30            # stop loss threshold (%)
COOLDOWN_SECONDS = 3600       # 1 hour cooldown after stop-loss
MIN_LIQUIDITY_USDC = 1000     # minimum market liquidity
MIN_TIME_TO_EXPIRY_H = 24     # minimum hours before expiry
MAX_TIME_TO_EXPIRY_H = 168    # maximum hours before expiry (7 days)

# ── Scheduler intervals (seconds) ──────────────────────────────────
FAST_LOOP_INTERVAL = 300      # 5 min
MEDIUM_LOOP_INTERVAL = 1800   # 30 min
SLOW_LOOP_INTERVAL = 14400    # 4 hours
DAILY_LOOP_HOUR_UTC = 6       # 06:00 UTC

# ── HTTP rate limits ────────────────────────────────────────────────
GAMMA_API_BASE = "https://gamma-api.polymarket.com"
CLOB_API_BASE = "https://clob.polymarket.com"
GAMMA_REQ_PER_SEC = 2
CLOB_REQ_PER_SEC = 1

# ── Paths ───────────────────────────────────────────────────────────
DB_PATH = os.environ.get("PM_DB_PATH", "./data/polymarket.db")

# ── Dry-run mode ────────────────────────────────────────────────────
DRY_RUN: bool = os.environ.get("PM_DRY_RUN", "1") == "1"

# ── Alert notifications (AWS SES) ──────────────────────────────────
ALERT_EMAIL: str = os.environ.get("PM_ALERT_EMAIL", "")
SES_REGION: str = os.environ.get("PM_SES_REGION", "us-east-1")
SES_FROM: str = os.environ.get("PM_SES_FROM", "")
SES_AWS_ACCESS_KEY_ID: str = os.environ.get("PM_SES_AWS_ACCESS_KEY_ID", "")
SES_AWS_SECRET_ACCESS_KEY: str = os.environ.get("PM_SES_AWS_SECRET_ACCESS_KEY", "")
