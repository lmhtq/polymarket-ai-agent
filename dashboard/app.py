"""Polymarket Agent — monitoring dashboard (FastAPI + Jinja2 SSR)."""

import os
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

# Allow running standalone or as module
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db as database
import config

app = FastAPI(title="Polymarket Agent Dashboard")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


@app.on_event("startup")
def startup():
    database.init_db()


def _summary() -> dict:
    conn = database.db()
    try:
        # Total P&L = sum of realized across all days + current unrealized
        pnl_row = conn.execute(
            "SELECT COALESCE(SUM(realized_pnl), 0) as total FROM pm_daily_pnl"
        ).fetchone()

        # Today's P&L
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        today_row = conn.execute(
            "SELECT realized_pnl, total_pnl, num_trades FROM pm_daily_pnl WHERE date=?", (today,)
        ).fetchone()

        # Positions
        positions = conn.execute("SELECT * FROM pm_positions").fetchall()
        exposure = sum(r["size"] * r["avg_cost"] for r in positions)
        unrealized = sum(r["unrealized_pnl"] or 0 for r in positions)

        total_realized = pnl_row["total"]
        cash = round(config.MAX_EXPOSURE_USDC + total_realized - exposure, 2)
        market_value = round(exposure + unrealized, 2)

        return {
            "total_pnl": round(total_realized + unrealized, 2),
            "today_pnl": round((today_row["realized_pnl"] or 0) + unrealized if today_row else unrealized, 2),
            "today_trades": (today_row["num_trades"] if today_row else 0),
            "num_positions": len(positions),
            "cash": cash,
            "market_value": market_value,
            "equity": round(cash + market_value, 2),
            "unrealized_pnl": round(unrealized, 2),
            "dry_run": config.DRY_RUN,
        }
    finally:
        conn.close()


def _positions() -> list[dict]:
    conn = database.db()
    try:
        rows = conn.execute(
            """SELECT p.*, m.question FROM pm_positions p
               LEFT JOIN pm_markets m ON p.condition_id = m.condition_id
               ORDER BY p.unrealized_pnl DESC"""
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            if d.get("avg_cost") and d.get("avg_cost") > 0:
                d["loss_pct"] = round(
                    (d["avg_cost"] - (d["current_price"] or d["avg_cost"]))
                    / d["avg_cost"] * 100, 1
                )
                d["stop_distance"] = round(config.STOP_LOSS_PCT - max(0, d["loss_pct"]), 1)
            else:
                d["loss_pct"] = 0
                d["stop_distance"] = config.STOP_LOSS_PCT
            result.append(d)
        return result
    finally:
        conn.close()


def _recent_trades(limit: int = 20) -> list[dict]:
    conn = database.db()
    try:
        rows = conn.execute(
            """SELECT t.*, m.question FROM pm_trades t
               LEFT JOIN pm_markets m ON t.condition_id = m.condition_id
               ORDER BY t.created_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _signal_queue(limit: int = 15) -> list[dict]:
    conn = database.db()
    try:
        # 每个市场只取最新一条分析，避免重复
        rows = conn.execute(
            """SELECT a.*, m.question
               FROM pm_analyses a
               JOIN (
                   SELECT condition_id, MAX(id) AS max_id
                   FROM pm_analyses
                   WHERE recommended != 'skip'
                   GROUP BY condition_id
               ) latest ON a.id = latest.max_id
               LEFT JOIN pm_markets m ON a.condition_id = m.condition_id
               ORDER BY a.created_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _pnl_series(days: int = 30) -> list[dict]:
    conn = database.db()
    try:
        rows = conn.execute(
            "SELECT date, total_pnl, realized_pnl, unrealized_pnl, exposure "
            "FROM pm_daily_pnl ORDER BY date DESC LIMIT ?",
            (days,),
        ).fetchall()
        return [dict(r) for r in reversed(rows)]
    finally:
        conn.close()


# ── HTML page ───────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {
        "request": request,
        "summary": _summary(),
        "positions": _positions(),
        "trades": _recent_trades(),
        "signals": _signal_queue(),
        "pnl_series": _pnl_series(),
        "now": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    })


# ── JSON API ────────────────────────────────────────────────────────

@app.get("/api/summary")
async def api_summary():
    return JSONResponse(_summary())


@app.get("/api/positions")
async def api_positions():
    return JSONResponse(_positions())


@app.get("/api/trades")
async def api_trades(limit: int = 20):
    return JSONResponse(_recent_trades(min(limit, 100)))


@app.get("/api/pnl")
async def api_pnl(days: int = 30):
    return JSONResponse(_pnl_series(min(days, 365)))


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "ts": int(time.time()), "dry_run": config.DRY_RUN}
