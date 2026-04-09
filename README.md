# 🔮 Polymarket AI Agent

An autonomous prediction market trading agent that uses **tiered LLM reasoning** to analyze news, estimate probabilities, and trade on [Polymarket](https://polymarket.com).

> ⚠️ **Disclaimer**: This is a research/educational project. Our 25-day paper trading test produced a **net loss of -$25 on $286 invested**. See [Honest Results](#-honest-results) below. Do not use real money without understanding the risks.

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐     ┌───────────────┐
│  Crawlers    │────▶│  LLM Scoring │────▶│  LLM Analysis│────▶│  Kelly Sizing  │
│ RSS/Reddit/  │     │  Tier 0 → 1  │     │  Tier 2 → 3  │     │  Edge Filter   │
│ Polymarket   │     │  Relevance   │     │  Probability │     │  Risk Limits   │
└─────────────┘     └──────────────┘     └──────────────┘     └───────┬───────┘
                                                                       │
                    ┌──────────────┐     ┌──────────────┐             │
                    │  Dashboard   │◀────│  SQLite DB   │◀────────────┘
                    │  FastAPI     │     │  WAL mode    │     ┌───────────────┐
                    └──────────────┘     └──────────────┘     │  Executor     │
                                                               │  Paper / CLOB │
                                                               └───────────────┘
```

### Processing Pipeline

| Stage | Tier | Models | Purpose |
|-------|------|--------|---------|
| T0 — Classification | 0 (fast) | mimo / gpt-4o-mini | Classify news relevance (1-10) |
| T1 — Scoring | 1 (mid) | MiniMax / Doubao | Score market-news pairs |
| T2 — Estimation | 2 (smart) | Gemini 2.5 Pro / GPT-4.1 | Estimate probability & confidence |
| T3 — Deep Analysis | 3 (premium) | GPT-4.5 / Gemini Pro | Full event analysis with reasoning |
| Sizing | — | Kelly criterion | Position sizing with fractional Kelly |
| Risk | — | Rule-based | Position limits, exposure caps, stop-loss |

## Quick Start

### 1. Clone & Install

```bash
git clone https://github.com/lmhtq1991/polymarket-ai-agent.git
cd polymarket-ai-agent
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your API keys
```

At minimum, you need:
- `GPTSAPI_API_KEY` — routes to GPT-4 / Gemini / Claude via OpenAI-compatible proxy
- `PM_DRY_RUN=1` — **always start with paper trading**

### 3. Run

```bash
# Paper trading (default, safe)
python scheduler.py

# Dashboard (optional, separate terminal)
uvicorn dashboard.app:app --host 0.0.0.0 --port 8080
```

## Configuration Reference

All settings are in `config.py` and can be overridden via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `POLYMARKET_PRIVATE_KEY` | — | Polygon wallet private key |
| `GPTSAPI_API_KEY` | — | Main LLM API key (OpenAI-compatible) |
| `PM_DRY_RUN` | `1` | Paper trading mode (`1`=on, `0`=off) |
| `PM_DB_PATH` | `./data/polymarket.db` | SQLite database path |
| `MAX_POSITION_USDC` | `50` | Max position size per market ($) |
| `MAX_EXPOSURE_USDC` | `200` | Total portfolio cap ($) |
| `MIN_EDGE_PCT` | `5` | Minimum edge to enter trade (%) |
| `KELLY_FRACTION` | `0.25` | Fractional Kelly multiplier |
| `STOP_LOSS_PCT` | `30` | Stop-loss threshold (%) |

See `.env.example` for the full list.

## 📊 Honest Results

We ran this agent in paper trading mode for **25 days** (Feb 25 – Mar 21, 2025):

| Metric | Value |
|--------|-------|
| Total trades | 40 |
| Analyses run | 2,816 |
| Signals generated | 5,308 |
| Realized P&L | **-$81.68** |
| Unrealized P&L | +$56.72 |
| Net P&L | **-$24.96** |
| Capital deployed | ~$286 |

**Key takeaway**: Pure LLM-based prediction does not generate consistent alpha on Polymarket. The academic literature confirms this — LLM Brier scores (~0.10) are slightly better than market consensus (~0.12) but not enough to overcome the 2% spread after fees.

See [docs/RESEARCH.md](docs/RESEARCH.md) for a detailed analysis of LLM + prediction market profitability research.

## Project Structure

```
├── scheduler.py           # Main entry point — 4-frequency loop scheduler
├── config.py              # All configuration & environment variables
├── db.py                  # SQLite database layer (WAL mode)
├── llm.py                 # Tiered LLM client with auto-fallback
├── notify.py              # Email alert notifications (AWS SES)
├── crawler/
│   ├── polymarket.py      # Polymarket API crawler & price monitor
│   ├── rss.py             # RSS/Atom news feed crawler
│   └── reddit.py          # Reddit news crawler
├── analyzer/
│   ├── market_classifier.py  # T0: LLM market categorization
│   ├── news_scorer.py        # T0/T1: News relevance scoring
│   └── event_analyzer.py     # T2/T3: Probability estimation
├── strategy/
│   └── edge_filter.py     # Kelly sizing + trade gating
├── executor/
│   ├── clob.py            # Live CLOB order execution
│   └── paper.py           # Paper trading simulator
├── risk/
│   ├── limits.py          # Pre-trade risk checks
│   └── monitor.py         # Position monitoring & stop-loss
├── dashboard/
│   ├── app.py             # FastAPI dashboard server
│   └── templates/         # Jinja2 HTML templates
└── docs/
    └── RESEARCH.md        # LLM + Polymarket profitability research
```

## Known Limitations

1. **No alpha from pure prediction** — LLMs are good but not better than well-calibrated prediction markets
2. **No arbitrage** — The agent only does directional bets, not cross-market arbitrage
3. **5-minute polling** — Too slow for speed-based alpha; news bots with <1s latency dominate
4. **Single-market only** — No portfolio optimization or correlation-aware position management
5. **LLM API dependency** — All intelligence comes from external LLM calls; latency varies

## Potential Improvements

- **Cross-market arbitrage**: Use LLM to find logical contradictions across related markets
- **Multi-agent ensemble**: Run multiple LLMs and vote (see [PolySwarm paper](https://arxiv.org/abs/2604.03888))
- **Market making**: Provide liquidity instead of taking directional bets
- **Real-time news**: Replace RSS polling with WebSocket news feeds

## License

MIT — see [LICENSE](LICENSE).

## Acknowledgments

Built with:
- [py-clob-client](https://github.com/Polymarket/py-clob-client) — Polymarket CLOB SDK
- [Gamma API](https://gamma-api.polymarket.com) — Polymarket market data
- Various LLM providers via OpenAI-compatible API
