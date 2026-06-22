from __future__ import annotations

import asyncio
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from .config import Settings
from .db import Database
from .strategy import StrategyConfig, decide_market
from .telegram import TelegramNotifier
from .upbit import UpbitAPIError, UpbitClient, parse_order_fill


class BotEngine:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        upbit: UpbitClient,
        telegram: TelegramNotifier,
    ):
        self.settings = settings
        self.db = db
        self.upbit = upbit
        self.telegram = telegram
        self._task: Optional[asyncio.Task[None]] = None
        self._cycle_lock = threading.Lock()

    async def start_background_loop(self) -> None:
        current = self.db.get_state("enabled")
        if current is None:
            self.db.set_state("enabled", self.settings.start_enabled)
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._scheduler_loop())

    def is_enabled(self) -> bool:
        return (self.db.get_state("enabled", "False") or "False").lower() == "true"

    def set_enabled(self, enabled: bool) -> None:
        self.db.set_state("enabled", enabled)
        self.db.log_event("info", "bot_enabled", "Bot enabled changed", {"enabled": enabled})
        self._notify(f"ProjectBTC 봇 {'시작' if enabled else '정지'}")

    async def run_now(self) -> dict[str, Any]:
        return await asyncio.to_thread(self.run_cycle, "manual")

    async def _scheduler_loop(self) -> None:
        while True:
            try:
                if self.is_enabled() and self._is_due():
                    await asyncio.to_thread(self.run_cycle, "schedule")
            except Exception as exc:  # noqa: BLE001
                self.db.log_event("error", "scheduler_error", str(exc), {"type": type(exc).__name__})
                self._notify(f"ProjectBTC 스케줄러 오류: {exc}")
            await asyncio.sleep(30)

    def _is_due(self) -> bool:
        now = self._now_kst()
        run_slot = self._current_run_slot(now)
        if self.db.get_state("last_run_slot") == run_slot:
            return False

        return now >= self._current_run_slot_start(now) + timedelta(minutes=self.settings.run_offset_minutes)

    def run_cycle(self, trigger: str) -> dict[str, Any]:
        if not self._cycle_lock.acquire(blocking=False):
            return {"ok": False, "message": "cycle_already_running"}

        run_id = str(uuid.uuid4())
        try:
            self.db.log_event("info", "cycle_start", "Trading cycle started", {"run_id": run_id, "trigger": trigger})
            result = self._run_cycle_locked(run_id, trigger)
            self.db.set_state("last_run_at", datetime.now(timezone.utc).isoformat())
            if trigger == "schedule":
                now = self._now_kst()
                self.db.set_state("last_run_slot", self._current_run_slot(now))
                self.db.set_state("last_run_date", now.date().isoformat())
            self.db.log_event("info", "cycle_done", "Trading cycle completed", {"run_id": run_id, **result})
            return {"ok": True, "run_id": run_id, **result}
        except Exception as exc:  # noqa: BLE001
            self.db.log_event(
                "error",
                "cycle_error",
                str(exc),
                {"run_id": run_id, "trigger": trigger, "type": type(exc).__name__},
            )
            self._notify(f"ProjectBTC 실행 오류: {exc}")
            return {"ok": False, "run_id": run_id, "message": str(exc), "type": type(exc).__name__}
        finally:
            self._cycle_lock.release()

    def _run_cycle_locked(self, run_id: str, trigger: str) -> dict[str, Any]:
        del trigger
        valid_markets = self._valid_markets()
        selected_markets = [market for market in self.settings.market_list if market in valid_markets]
        skipped = sorted(set(self.settings.market_list) - set(selected_markets))
        if skipped:
            self.db.log_event("warning", "market_skipped", "Unsupported markets skipped", {"markets": skipped})

        if not selected_markets:
            return {"orders": 0, "decisions": 0, "message": "no_valid_markets"}

        prices = self._latest_prices(selected_markets)
        safety = self._safety_snapshot(prices)
        if safety["loss_check_pnl_krw"] <= -abs(self.settings.daily_loss_limit_krw):
            self.set_enabled(False)
            self.db.log_event("warning", "daily_loss_stop", "Daily loss limit reached", safety)
            self._notify(f"ProjectBTC 손실 제한 도달: {safety['loss_check_pnl_krw']:.0f} KRW")
            return {"orders": 0, "decisions": 0, "message": "daily_loss_limit_reached", "safety": safety}

        orders_count = 0
        decisions_count = 0
        strategy_config = StrategyConfig(
            trend_sma_fast=self.settings.trend_sma_fast,
            trend_sma_slow=self.settings.trend_sma_slow,
            rsi_period=self.settings.rsi_period,
            rsi_buy_min=self.settings.rsi_buy_min,
            rsi_buy_max=self.settings.rsi_buy_max,
            rsi_sell=self.settings.rsi_sell,
            stop_loss_pct=self.settings.stop_loss_pct,
            max_position_krw_per_market=self.settings.max_position_krw_per_market,
        )

        for market in selected_markets:
            candles = self._completed_candles(market)
            position = self.db.get_position(market)
            decision = decide_market(market, candles, position, strategy_config)
            profile = self.settings.strategy_profile_map.get(market, self.settings.default_strategy_profile)
            indicators = {
                **decision.indicators,
                "strategy_profile": profile,
                "candle_unit": self.settings.candle_unit,
                "run_interval_minutes": self.settings.run_interval_minutes,
            }
            self.db.insert_decision(
                run_id,
                market,
                decision.action,
                decision.reason,
                decision.price,
                indicators,
            )
            decisions_count += 1

            if decision.action == "buy" and self._can_buy(market):
                self._buy(run_id, market, decision.price or prices.get(market) or 0)
                orders_count += 1
            elif decision.action == "sell" and float(position.get("volume") or 0) > 0:
                self._sell(run_id, market, position, decision.price or prices.get(market) or 0)
                orders_count += 1

        final_prices = self._latest_prices(selected_markets)
        self._store_equity_snapshot(final_prices)
        return {"orders": orders_count, "decisions": decisions_count, "markets": selected_markets}

    def _valid_markets(self) -> set[str]:
        markets = self.upbit.get_markets()
        return {item["market"] for item in markets if item.get("market", "").startswith("KRW-")}

    def _latest_prices(self, markets: list[str]) -> dict[str, float]:
        tickers = self.upbit.get_ticker(markets)
        return {item["market"]: float(item["trade_price"]) for item in tickers}

    def _completed_candles(self, market: str) -> list[dict[str, Any]]:
        if self.settings.candle_unit == "days":
            today = self._now_kst().date().isoformat()
            raw = self.upbit.get_daily_candles(market, self.settings.candle_count + 5)
            completed = [
                candle
                for candle in raw
                if str(candle.get("candle_date_time_kst", ""))[:10] < today
            ]
            return list(reversed(completed))

        unit = self._minute_unit()
        current_slot = self._current_candle_slot(self._now_kst())
        raw = self.upbit.get_minute_candles(market, unit=unit, count=min(self.settings.candle_count + 5, 200))
        completed = [
            candle
            for candle in raw
            if str(candle.get("candle_date_time_kst", "")) < current_slot
        ]
        return list(reversed(completed))

    def _can_buy(self, market: str) -> bool:
        if self.settings.order_krw < self.settings.min_order_krw:
            self.db.log_event("warning", "buy_blocked", "Order amount below minimum", {"market": market})
            return False

        positions = self.db.list_positions()
        total_invested = sum(float(item["invested_krw"]) for item in positions)
        position = self.db.get_position(market)
        market_invested = float(position["invested_krw"])
        active_capital_limit = min(self.settings.starting_capital_krw, self.settings.max_total_capital_krw)
        if total_invested + self.settings.order_krw > active_capital_limit:
            self.db.log_event("warning", "buy_blocked", "Total capital limit reached", {"market": market})
            return False
        if market_invested + self.settings.order_krw > self.settings.max_position_krw_per_market:
            self.db.log_event("warning", "buy_blocked", "Market position limit reached", {"market": market})
            return False
        if self.settings.live_trading and not self.upbit.has_credentials:
            self.db.log_event("error", "buy_blocked", "Live trading credentials missing", {"market": market})
            return False
        return True

    def _buy(self, run_id: str, market: str, fallback_price: float) -> None:
        if fallback_price <= 0:
            self.db.log_event("warning", "buy_skipped", "No fallback price", {"market": market})
            return

        amount = self.settings.order_krw
        if not self.settings.live_trading:
            if not self.settings.paper_trading:
                self.db.insert_order(
                    run_id,
                    market,
                    side="bid",
                    order_type="market_price",
                    status="dry_run_signal",
                    requested_krw=amount,
                    avg_price=fallback_price,
                    raw={"dry_run": True},
                )
                self.db.log_event(
                    "info",
                    "dry_run_buy_signal",
                    "Buy signal recorded without paper position",
                    {"market": market, "requested_krw": amount},
                )
                return

            fee = amount * self.settings.fee_rate
            gross = amount - fee
            volume = gross / fallback_price
            self.db.apply_buy(market, volume, gross, fee)
            self.db.insert_order(
                run_id,
                market,
                side="bid",
                order_type="market_price",
                status="simulated_filled",
                requested_krw=amount,
                avg_price=fallback_price,
                executed_volume=volume,
                gross_krw=gross,
                paid_fee=fee,
                raw={"simulated": True},
            )
            self._notify(f"ProjectBTC 모의 매수 {market}: {amount:,.0f} KRW")
            return

        order = self.upbit.create_market_buy(market, amount)
        detail = self._fetch_order_detail(order)
        fill = parse_order_fill(detail, fallback_price=fallback_price, fallback_gross_krw=amount)
        volume = float(fill["executed_volume"] or 0)
        gross_krw = float(fill["gross_krw"] or 0)
        paid_fee = float(fill["paid_fee"] or 0)
        if volume > 0:
            self.db.apply_buy(market, volume, gross_krw, paid_fee)
        self.db.insert_order(
            run_id,
            market,
            side="bid",
            order_type="market_price",
            status=str(fill["status"]),
            requested_krw=amount,
            exchange_uuid=str(fill["exchange_uuid"] or ""),
            avg_price=float(fill["avg_price"] or fallback_price),
            executed_volume=volume,
            gross_krw=gross_krw,
            paid_fee=paid_fee,
            raw=detail,
        )
        self._notify(f"ProjectBTC 실매수 {market}: {amount:,.0f} KRW")

    def _sell(self, run_id: str, market: str, position: dict[str, Any], fallback_price: float) -> None:
        volume = float(position.get("volume") or 0)
        if volume <= 0 or fallback_price <= 0:
            return

        if not self.settings.live_trading:
            if not self.settings.paper_trading:
                self.db.insert_order(
                    run_id,
                    market,
                    side="ask",
                    order_type="market",
                    status="dry_run_signal",
                    requested_volume=volume,
                    avg_price=fallback_price,
                    raw={"dry_run": True},
                )
                self.db.log_event(
                    "info",
                    "dry_run_sell_signal",
                    "Sell signal recorded without paper position",
                    {"market": market, "requested_volume": volume},
                )
                return

            gross = volume * fallback_price
            fee = gross * self.settings.fee_rate
            realized = self.db.apply_sell(market, volume, gross, fee)
            self.db.insert_order(
                run_id,
                market,
                side="ask",
                order_type="market",
                status="simulated_filled",
                requested_volume=volume,
                avg_price=fallback_price,
                executed_volume=volume,
                gross_krw=gross,
                paid_fee=fee,
                realized_pnl_krw=realized,
                raw={"simulated": True},
            )
            self._notify(f"ProjectBTC 모의 매도 {market}: 손익 {realized:,.0f} KRW")
            return

        if not self.upbit.has_credentials:
            self.db.log_event("error", "sell_blocked", "Live trading credentials missing", {"market": market})
            return

        order = self.upbit.create_market_sell(market, volume)
        detail = self._fetch_order_detail(order)
        fill = parse_order_fill(detail, fallback_price=fallback_price, fallback_gross_krw=volume * fallback_price)
        executed_volume = float(fill["executed_volume"] or 0)
        gross_krw = float(fill["gross_krw"] or 0)
        paid_fee = float(fill["paid_fee"] or 0)
        realized = self.db.apply_sell(market, executed_volume, gross_krw, paid_fee)
        self.db.insert_order(
            run_id,
            market,
            side="ask",
            order_type="market",
            status=str(fill["status"]),
            requested_volume=volume,
            exchange_uuid=str(fill["exchange_uuid"] or ""),
            avg_price=float(fill["avg_price"] or fallback_price),
            executed_volume=executed_volume,
            gross_krw=gross_krw,
            paid_fee=paid_fee,
            realized_pnl_krw=realized,
            raw=detail,
        )
        self._notify(f"ProjectBTC 실매도 {market}: 손익 {realized:,.0f} KRW")

    def _fetch_order_detail(self, order: dict[str, Any]) -> dict[str, Any]:
        order_uuid = order.get("uuid")
        if not order_uuid:
            return order
        time.sleep(1.0)
        try:
            return self.upbit.get_order(order_uuid)
        except UpbitAPIError:
            return order

    def _safety_snapshot(self, prices: dict[str, float]) -> dict[str, Any]:
        positions = self.db.list_positions()
        invested = sum(float(item["invested_krw"]) for item in positions)
        realized = sum(float(item["realized_pnl_krw"]) for item in positions)
        unrealized = 0.0
        items = []
        for position in positions:
            market = position["market"]
            price = prices.get(market)
            if not price:
                continue
            market_value = float(position["volume"]) * price
            market_unrealized = market_value - float(position["invested_krw"])
            unrealized += market_unrealized
            items.append(
                {
                    "market": market,
                    "price": price,
                    "market_value_krw": market_value,
                    "unrealized_pnl_krw": market_unrealized,
                }
            )
        bot_pnl = realized + unrealized
        daily_baseline = self._today_pnl_baseline()
        daily_pnl = bot_pnl - daily_baseline if daily_baseline is not None else 0.0
        return {
            "invested_krw": invested,
            "realized_pnl_krw": realized,
            "unrealized_pnl_krw": unrealized,
            "bot_pnl_krw": bot_pnl,
            "daily_pnl_krw": daily_pnl,
            "loss_check_pnl_krw": min(bot_pnl, daily_pnl),
            "positions": items,
        }

    def _store_equity_snapshot(self, prices: dict[str, float]) -> None:
        snapshot = self._safety_snapshot(prices)
        total = snapshot["invested_krw"] + snapshot["unrealized_pnl_krw"]
        self.db.insert_equity_snapshot(
            total_krw=total,
            invested_krw=float(snapshot["invested_krw"]),
            unrealized_pnl_krw=float(snapshot["unrealized_pnl_krw"]),
            realized_pnl_krw=float(snapshot["realized_pnl_krw"]),
            data=snapshot,
        )

    def status(self) -> dict[str, Any]:
        selected_markets = self.settings.market_list
        prices: dict[str, float] = {}
        try:
            prices = self._latest_prices(selected_markets)
        except Exception as exc:  # noqa: BLE001
            self.db.log_event("warning", "status_price_error", str(exc), {"type": type(exc).__name__})

        return {
            "app_name": self.settings.app_name,
            "enabled": self.is_enabled(),
            "live_trading": self.settings.live_trading,
            "paper_trading": self.settings.paper_trading,
            "telegram_configured": self.telegram.configured,
            "markets": selected_markets,
            "candle_unit": self.settings.candle_unit,
            "run_interval_minutes": self.settings.run_interval_minutes,
            "run_offset_minutes": self.settings.run_offset_minutes,
            "last_run_date": self.db.get_state("last_run_date"),
            "last_run_slot": self.db.get_state("last_run_slot"),
            "last_run_at": self.db.get_state("last_run_at"),
            "next_run_at_kst": self._next_run_at_label(),
            "settings": {
                "starting_capital_krw": self.settings.starting_capital_krw,
                "max_total_capital_krw": self.settings.max_total_capital_krw,
                "active_capital_limit_krw": min(
                    self.settings.starting_capital_krw,
                    self.settings.max_total_capital_krw,
                ),
                "order_krw": self.settings.order_krw,
                "daily_loss_limit_krw": self.settings.daily_loss_limit_krw,
                "max_position_krw_per_market": self.settings.max_position_krw_per_market,
            },
            "prices": prices,
            "positions": self.db.list_positions(),
            "safety": self._safety_snapshot(prices),
        }

    def _next_run_at_label(self) -> str:
        now = self._now_kst()
        target = self._current_run_slot_start(now) + timedelta(minutes=self.settings.run_offset_minutes)
        while now >= target or self.db.get_state("last_run_slot") == self._current_run_slot(target):
            target = target + timedelta(minutes=self.settings.run_interval_minutes)
        return target.isoformat()

    def _minute_unit(self) -> int:
        if self.settings.candle_unit.startswith("minutes"):
            return int(self.settings.candle_unit.replace("minutes", ""))
        raise ValueError(f"Unsupported candle unit: {self.settings.candle_unit}")

    def _current_run_slot(self, now: datetime) -> str:
        return self._current_run_slot_start(now).isoformat()

    def _current_run_slot_start(self, now: datetime) -> datetime:
        interval = max(1, self.settings.run_interval_minutes)
        total_minutes = now.hour * 60 + now.minute
        slot_total = (total_minutes // interval) * interval
        slot_hour = slot_total // 60
        slot_minute = slot_total % 60
        return now.replace(hour=slot_hour, minute=slot_minute, second=0, microsecond=0)

    def _current_candle_slot(self, now: datetime) -> str:
        if self.settings.candle_unit == "days":
            return now.date().isoformat()
        unit = self._minute_unit()
        total_minutes = now.hour * 60 + now.minute
        slot_total = (total_minutes // unit) * unit
        slot = now.replace(hour=slot_total // 60, minute=slot_total % 60, second=0, microsecond=0)
        return slot.strftime("%Y-%m-%dT%H:%M:%S")

    def _now_kst(self) -> datetime:
        return datetime.now(ZoneInfo(self.settings.timezone))

    def _today_pnl_baseline(self) -> Optional[float]:
        now = self._now_kst()
        start_kst = now.replace(hour=0, minute=0, second=0, microsecond=0)
        start_utc = start_kst.astimezone(timezone.utc).isoformat()
        row = self.db.query_one(
            """
            SELECT realized_pnl_krw + unrealized_pnl_krw AS pnl
            FROM equity_snapshots
            WHERE ts >= ?
            ORDER BY ts ASC
            LIMIT 1
            """,
            (start_utc,),
        )
        return float(row["pnl"]) if row else None

    def _notify(self, message: str) -> None:
        try:
            self.telegram.send(message)
        except Exception as exc:  # noqa: BLE001
            self.db.log_event("warning", "telegram_error", str(exc), {"type": type(exc).__name__})
