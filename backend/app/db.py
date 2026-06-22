from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Union


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()

    def init(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    level TEXT NOT NULL,
                    type TEXT NOT NULL,
                    message TEXT NOT NULL,
                    data_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS decisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    ts TEXT NOT NULL,
                    market TEXT NOT NULL,
                    action TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    price REAL,
                    indicators_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    ts TEXT NOT NULL,
                    market TEXT NOT NULL,
                    side TEXT NOT NULL,
                    order_type TEXT NOT NULL,
                    requested_krw REAL,
                    requested_volume REAL,
                    exchange_uuid TEXT,
                    status TEXT NOT NULL,
                    avg_price REAL,
                    executed_volume REAL,
                    gross_krw REAL,
                    paid_fee REAL,
                    realized_pnl_krw REAL,
                    raw_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS positions (
                    market TEXT PRIMARY KEY,
                    volume REAL NOT NULL DEFAULT 0,
                    avg_price REAL NOT NULL DEFAULT 0,
                    invested_krw REAL NOT NULL DEFAULT 0,
                    realized_pnl_krw REAL NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS equity_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    total_krw REAL NOT NULL,
                    invested_krw REAL NOT NULL,
                    unrealized_pnl_krw REAL NOT NULL,
                    realized_pnl_krw REAL NOT NULL,
                    data_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS bot_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    def query(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def query_one(self, sql: str, params: tuple[Any, ...] = ()) -> Optional[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return int(cur.lastrowid)

    def set_state(self, key: str, value: Union[str, bool, int, float]) -> None:
        self.execute(
            """
            INSERT INTO bot_state(key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (key, str(value), utc_now_iso()),
        )

    def get_state(self, key: str, default: Optional[str] = None) -> Optional[str]:
        row = self.query_one("SELECT value FROM bot_state WHERE key = ?", (key,))
        return row["value"] if row else default

    def log_event(
        self,
        level: str,
        event_type: str,
        message: str,
        data: Optional[dict[str, Any]] = None,
    ) -> int:
        return self.execute(
            """
            INSERT INTO events(ts, level, type, message, data_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (utc_now_iso(), level, event_type, message, json.dumps(data or {}, ensure_ascii=False)),
        )

    def insert_decision(
        self,
        run_id: str,
        market: str,
        action: str,
        reason: str,
        price: Optional[float],
        indicators: dict[str, Any],
    ) -> int:
        return self.execute(
            """
            INSERT INTO decisions(run_id, ts, market, action, reason, price, indicators_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                utc_now_iso(),
                market,
                action,
                reason,
                price,
                json.dumps(indicators, ensure_ascii=False),
            ),
        )

    def insert_order(
        self,
        run_id: str,
        market: str,
        side: str,
        order_type: str,
        status: str,
        requested_krw: Optional[float] = None,
        requested_volume: Optional[float] = None,
        exchange_uuid: Optional[str] = None,
        avg_price: Optional[float] = None,
        executed_volume: Optional[float] = None,
        gross_krw: Optional[float] = None,
        paid_fee: Optional[float] = None,
        realized_pnl_krw: Optional[float] = None,
        raw: Optional[dict[str, Any]] = None,
    ) -> int:
        return self.execute(
            """
            INSERT INTO orders(
                run_id, ts, market, side, order_type, requested_krw, requested_volume,
                exchange_uuid, status, avg_price, executed_volume, gross_krw, paid_fee,
                realized_pnl_krw, raw_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                utc_now_iso(),
                market,
                side,
                order_type,
                requested_krw,
                requested_volume,
                exchange_uuid,
                status,
                avg_price,
                executed_volume,
                gross_krw,
                paid_fee,
                realized_pnl_krw,
                json.dumps(raw or {}, ensure_ascii=False),
            ),
        )

    def get_position(self, market: str) -> dict[str, Any]:
        row = self.query_one("SELECT * FROM positions WHERE market = ?", (market,))
        if row:
            return row
        return {
            "market": market,
            "volume": 0.0,
            "avg_price": 0.0,
            "invested_krw": 0.0,
            "realized_pnl_krw": 0.0,
            "updated_at": utc_now_iso(),
        }

    def list_positions(self) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM positions ORDER BY market")

    def apply_buy(self, market: str, volume: float, gross_krw: float, fee: float) -> dict[str, Any]:
        if volume <= 0:
            raise ValueError("Buy volume must be greater than zero.")

        position = self.get_position(market)
        old_volume = float(position["volume"])
        old_invested = float(position["invested_krw"])
        new_volume = old_volume + volume
        new_invested = old_invested + gross_krw + fee
        new_avg_price = new_invested / new_volume

        self.execute(
            """
            INSERT INTO positions(market, volume, avg_price, invested_krw, realized_pnl_krw, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(market) DO UPDATE SET
                volume = excluded.volume,
                avg_price = excluded.avg_price,
                invested_krw = excluded.invested_krw,
                realized_pnl_krw = excluded.realized_pnl_krw,
                updated_at = excluded.updated_at
            """,
            (
                market,
                new_volume,
                new_avg_price,
                new_invested,
                float(position["realized_pnl_krw"]),
                utc_now_iso(),
            ),
        )
        return self.get_position(market)

    def apply_sell(self, market: str, volume: float, gross_krw: float, fee: float) -> float:
        position = self.get_position(market)
        old_volume = float(position["volume"])
        if old_volume <= 0:
            return 0.0

        sell_volume = min(volume, old_volume)
        avg_price = float(position["avg_price"])
        cost_basis = avg_price * sell_volume
        net_proceeds = gross_krw - fee
        realized = net_proceeds - cost_basis

        new_volume = max(0.0, old_volume - sell_volume)
        new_invested = avg_price * new_volume if new_volume > 0 else 0.0
        new_avg_price = avg_price if new_volume > 0 else 0.0
        total_realized = float(position["realized_pnl_krw"]) + realized

        self.execute(
            """
            INSERT INTO positions(market, volume, avg_price, invested_krw, realized_pnl_krw, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(market) DO UPDATE SET
                volume = excluded.volume,
                avg_price = excluded.avg_price,
                invested_krw = excluded.invested_krw,
                realized_pnl_krw = excluded.realized_pnl_krw,
                updated_at = excluded.updated_at
            """,
            (market, new_volume, new_avg_price, new_invested, total_realized, utc_now_iso()),
        )
        return realized

    def insert_equity_snapshot(
        self,
        total_krw: float,
        invested_krw: float,
        unrealized_pnl_krw: float,
        realized_pnl_krw: float,
        data: dict[str, Any],
    ) -> int:
        return self.execute(
            """
            INSERT INTO equity_snapshots(
                ts, total_krw, invested_krw, unrealized_pnl_krw, realized_pnl_krw, data_json
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                utc_now_iso(),
                total_krw,
                invested_krw,
                unrealized_pnl_krw,
                realized_pnl_krw,
                json.dumps(data, ensure_ascii=False),
            ),
        )

    def recent_orders(self, limit: int = 50) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM orders ORDER BY id DESC LIMIT ?", (limit,))

    def recent_decisions(self, limit: int = 100) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM decisions ORDER BY id DESC LIMIT ?", (limit,))

    def recent_events(self, limit: int = 100) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))

    def recent_equity(self, limit: int = 100) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM equity_snapshots ORDER BY id DESC LIMIT ?", (limit,))

    def export_all(self) -> dict[str, Any]:
        return {
            "events": self.recent_events(10000),
            "decisions": self.recent_decisions(10000),
            "orders": self.recent_orders(10000),
            "positions": self.list_positions(),
            "equity_snapshots": self.recent_equity(10000),
        }
