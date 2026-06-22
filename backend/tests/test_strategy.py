from __future__ import annotations

from app.strategy import StrategyConfig, decide_market, rsi, sma


def candles_from_closes(closes: list[float]) -> list[dict[str, float]]:
    return [{"trade_price": close} for close in closes]


def config() -> StrategyConfig:
    return StrategyConfig(
        trend_sma_fast=20,
        trend_sma_slow=60,
        rsi_period=14,
        rsi_buy_min=38,
        rsi_buy_max=58,
        rsi_sell=72,
        stop_loss_pct=5,
        max_position_krw_per_market=15000,
    )


def test_sma_uses_latest_period() -> None:
    assert sma([1, 2, 3, 4, 5], 3) == 4


def test_rsi_returns_100_when_no_losses() -> None:
    assert rsi([1, 2, 3, 4, 5, 6], 5) == 100


def test_stop_loss_sells_managed_position() -> None:
    closes = [100 + i * 0.2 for i in range(70)]
    closes[-1] = 90
    position = {"volume": 1, "avg_price": 100, "invested_krw": 100}

    decision = decide_market("KRW-BTC", candles_from_closes(closes), position, config())

    assert decision.action == "sell"
    assert decision.reason == "stop_loss"


def test_insufficient_candles_holds() -> None:
    decision = decide_market("KRW-BTC", candles_from_closes([1, 2, 3]), {}, config())

    assert decision.action == "hold"
    assert decision.reason.startswith("not_enough_candles")

