"""Polymarket Agent — SQLite database (WAL mode, idempotent schema)."""

import os
import sqlite3
import time

from config import DB_PATH


def db() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db() -> None:
    conn = db()
    try:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS pm_markets (
            condition_id   TEXT PRIMARY KEY,
            question       TEXT NOT NULL,
            slug           TEXT,
            category       TEXT,
            end_date       TEXT,
            active         INTEGER DEFAULT 1,
            tokens         TEXT,       -- JSON array of token ids
            outcome_prices TEXT,       -- JSON "yes,no" prices
            volume         REAL DEFAULT 0,
            liquidity      REAL DEFAULT 0,
            tradeable      INTEGER DEFAULT NULL,  -- NULL=unclassified, 1=tradeable, 0=skip
            created_at     INTEGER,
            updated_at     INTEGER
        );

        CREATE TABLE IF NOT EXISTS pm_snapshots (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            condition_id   TEXT NOT NULL,
            yes_price      REAL,
            no_price       REAL,
            volume_24h     REAL,
            liquidity      REAL,
            spread         REAL,
            ts             INTEGER NOT NULL,
            FOREIGN KEY (condition_id) REFERENCES pm_markets(condition_id)
        );
        CREATE INDEX IF NOT EXISTS idx_snap_cid_ts ON pm_snapshots(condition_id, ts);

        CREATE TABLE IF NOT EXISTS pm_signals (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            source         TEXT NOT NULL,      -- rss / reddit / crypto
            url            TEXT UNIQUE,
            title          TEXT,
            body           TEXT,
            published_at   INTEGER,
            relevance      INTEGER DEFAULT 0,  -- 0-100 from Tier 1
            matched_market TEXT,               -- condition_id
            scored_at      INTEGER,
            created_at     INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS pm_analyses (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            condition_id   TEXT NOT NULL,
            signal_ids     TEXT,               -- comma-separated
            llm_tier       INTEGER,
            est_probability REAL,
            confidence     INTEGER,            -- 0-100
            reasoning      TEXT,
            edge_pct       REAL,
            recommended    TEXT,               -- buy_yes / buy_no / skip
            created_at     INTEGER NOT NULL,
            FOREIGN KEY (condition_id) REFERENCES pm_markets(condition_id)
        );

        CREATE TABLE IF NOT EXISTS pm_trades (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            condition_id   TEXT NOT NULL,
            token_id       TEXT,
            side           TEXT NOT NULL,       -- BUY / SELL
            outcome        TEXT NOT NULL,       -- YES / NO
            price          REAL,
            size_usdc      REAL,
            order_id       TEXT,
            status         TEXT DEFAULT 'pending',  -- pending / filled / cancelled / failed
            analysis_id    INTEGER,
            created_at     INTEGER NOT NULL,
            filled_at      INTEGER,
            FOREIGN KEY (condition_id) REFERENCES pm_markets(condition_id),
            FOREIGN KEY (analysis_id) REFERENCES pm_analyses(id)
        );

        CREATE TABLE IF NOT EXISTS pm_positions (
            condition_id   TEXT PRIMARY KEY,
            outcome        TEXT NOT NULL,       -- YES / NO
            size           REAL NOT NULL,       -- number of shares
            avg_cost       REAL NOT NULL,       -- average entry price
            current_price  REAL,
            unrealized_pnl REAL,
            stop_loss_price REAL,
            cooldown_until INTEGER DEFAULT 0,
            opened_at      INTEGER,
            updated_at     INTEGER,
            FOREIGN KEY (condition_id) REFERENCES pm_markets(condition_id)
        );

        CREATE TABLE IF NOT EXISTS pm_daily_pnl (
            date           TEXT PRIMARY KEY,    -- YYYY-MM-DD
            realized_pnl   REAL DEFAULT 0,
            unrealized_pnl REAL DEFAULT 0,
            total_pnl      REAL DEFAULT 0,
            num_trades     INTEGER DEFAULT 0,
            exposure       REAL DEFAULT 0,
            created_at     INTEGER NOT NULL
        );
        """)
        conn.commit()

        # 迁移：为旧库补 tradeable 列
        try:
            conn.execute("ALTER TABLE pm_markets ADD COLUMN tradeable INTEGER DEFAULT NULL")
            conn.commit()
        except Exception:
            pass  # 列已存在
    finally:
        conn.close()


# ── Helper functions ────────────────────────────────────────────────

def upsert_market(m: dict) -> None:
    now = int(time.time())
    conn = db()
    try:
        conn.execute(
            """INSERT INTO pm_markets
               (condition_id, question, slug, category, end_date, active,
                tokens, outcome_prices, volume, liquidity, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(condition_id) DO UPDATE SET
                 question=excluded.question,
                 active=excluded.active,
                 tokens=excluded.tokens,
                 outcome_prices=excluded.outcome_prices,
                 volume=excluded.volume,
                 liquidity=excluded.liquidity,
                 updated_at=excluded.updated_at
            """,
            (
                m["condition_id"], m["question"], m.get("slug", ""),
                m.get("category", ""), m.get("end_date", ""),
                1 if m.get("active", True) else 0,
                m.get("tokens", ""), m.get("outcome_prices", ""),
                m.get("volume", 0), m.get("liquidity", 0),
                now, now,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def insert_snapshot(condition_id: str, yes_price: float, no_price: float,
                    volume_24h: float, liquidity: float, spread: float) -> None:
    now = int(time.time())
    conn = db()
    try:
        conn.execute(
            """INSERT INTO pm_snapshots
               (condition_id, yes_price, no_price, volume_24h, liquidity, spread, ts)
               VALUES (?,?,?,?,?,?,?)""",
            (condition_id, yes_price, no_price, volume_24h, liquidity, spread, now),
        )
        conn.commit()
    finally:
        conn.close()


def insert_signal(source: str, url: str, title: str, body: str,
                  published_at: int) -> int | None:
    now = int(time.time())
    conn = db()
    try:
        cur = conn.execute(
            """INSERT OR IGNORE INTO pm_signals
               (source, url, title, body, published_at, created_at)
               VALUES (?,?,?,?,?,?)""",
            (source, url, title, body[:4000] if body else "", published_at, now),
        )
        conn.commit()
        return cur.lastrowid if cur.rowcount > 0 else None
    finally:
        conn.close()


def get_active_markets(min_liquidity: float = 0, tradeable_only: bool = False) -> list[dict]:
    conn = db()
    try:
        if tradeable_only:
            rows = conn.execute(
                "SELECT * FROM pm_markets WHERE active=1 AND liquidity>=? AND tradeable=1 ORDER BY volume DESC",
                (min_liquidity,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM pm_markets WHERE active=1 AND liquidity>=? ORDER BY volume DESC",
                (min_liquidity,),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_unclassified_markets(limit: int = 50) -> list[dict]:
    conn = db()
    try:
        rows = conn.execute(
            "SELECT condition_id, question, category FROM pm_markets "
            "WHERE active=1 AND tradeable IS NULL ORDER BY volume DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def mark_market_tradeable(condition_id: str, tradeable: int) -> None:
    conn = db()
    try:
        conn.execute(
            "UPDATE pm_markets SET tradeable=? WHERE condition_id=?",
            (tradeable, condition_id),
        )
        conn.commit()
    finally:
        conn.close()


def get_positions() -> list[dict]:
    conn = db()
    try:
        rows = conn.execute("SELECT * FROM pm_positions").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print(f"Database initialized at {DB_PATH}")
