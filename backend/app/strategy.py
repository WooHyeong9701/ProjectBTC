from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass(frozen=True)
class StrategyConfig:
    trend_sma_fast: int
    trend_sma_slow: int
    rsi_period: int
    rsi_buy_min: float
    rsi_buy_max: float
    rsi_sell: float
    stop_loss_pct: float
    max_position_krw_per_market: int


@dataclass(frozen=True)
class StrategyDecision:
    action: str
    reason: str
    price: Optional[float]
    indicators: dict[str, Any]


def sma(values: list[float], period: int) -> Optional[float]:
    if len(values) < period or period <= 0:
        return None
    return sum(values[-period:]) / period


def rsi(values: list[float], period: int = 14) -> Optional[float]:
    if len(values) <= period:
        return None

    gains: list[float] = []
    losses: list[float] = []
    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    seed = changes[-period:]

    for change in seed:
        if change >= 0:
            gains.append(change)
            losses.append(0.0)
        else:
            gains.append(0.0)
            losses.append(abs(change))

    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def decide_market(
    market: str,
    candles: list[dict[str, Any]],
    position: dict[str, Any],
    config: StrategyConfig,
) -> StrategyDecision:
    del market
    closes = [float(candle["trade_price"]) for candle in candles if candle.get("trade_price")]
    required = max(config.trend_sma_slow, config.rsi_period) + 1
    if len(closes) < required:
        return StrategyDecision(
            action="hold",
            reason=f"not_enough_candles:{len(closes)}/{required}",
            price=closes[-1] if closes else None,
            indicators={"candle_count": len(closes)},
        )

    price = closes[-1]
    latest_candle = candles[-1]
    fast = sma(closes, config.trend_sma_fast)
    slow = sma(closes, config.trend_sma_slow)
    current_rsi = rsi(closes, config.rsi_period)
    volume = float(position.get("volume") or 0)
    avg_price = float(position.get("avg_price") or 0)
    invested = float(position.get("invested_krw") or 0)
    pnl_pct = ((price - avg_price) / avg_price * 100) if volume > 0 and avg_price > 0 else 0.0
    trend_ok = bool(fast and slow and price > slow and fast > slow)
    near_fast = bool(fast and price <= fast * 1.025)
    rsi_buy_ok = bool(current_rsi and config.rsi_buy_min <= current_rsi <= config.rsi_buy_max)

    indicators = {
        "price": round(price, 4),
        "sma_fast": round(fast, 4) if fast else None,
        "sma_slow": round(slow, 4) if slow else None,
        "rsi": round(current_rsi, 2) if current_rsi else None,
        "trend_ok": trend_ok,
        "near_fast": near_fast,
        "rsi_buy_ok": rsi_buy_ok,
        "position_volume": volume,
        "position_avg_price": avg_price,
        "position_invested_krw": invested,
        "pnl_pct": round(pnl_pct, 2),
        "latest_candle": {
            "candle_date_time_kst": latest_candle.get("candle_date_time_kst"),
            "opening_price": latest_candle.get("opening_price"),
            "high_price": latest_candle.get("high_price"),
            "low_price": latest_candle.get("low_price"),
            "trade_price": latest_candle.get("trade_price"),
            "candle_acc_trade_volume": latest_candle.get("candle_acc_trade_volume"),
            "candle_acc_trade_price": latest_candle.get("candle_acc_trade_price"),
        },
    }

    if volume > 0:
        if pnl_pct <= -abs(config.stop_loss_pct):
            return StrategyDecision("sell", "stop_loss", price, indicators)
        if slow and price < slow:
            return StrategyDecision("sell", "trend_break_below_sma_slow", price, indicators)
        if current_rsi and current_rsi >= config.rsi_sell and pnl_pct > 0:
            return StrategyDecision("sell", "rsi_overheated_profit_take", price, indicators)
        if invested < config.max_position_krw_per_market and trend_ok and near_fast and rsi_buy_ok:
            return StrategyDecision("buy", "scale_in_trend_pullback_rsi_ok", price, indicators)
        return StrategyDecision("hold", "position_held_no_sell_signal", price, indicators)

    if invested >= config.max_position_krw_per_market:
        return StrategyDecision("hold", "market_position_limit_reached", price, indicators)

    if trend_ok and near_fast and rsi_buy_ok:
        return StrategyDecision("buy", "trend_pullback_rsi_ok", price, indicators)

    return StrategyDecision("hold", "buy_conditions_not_met", price, indicators)
