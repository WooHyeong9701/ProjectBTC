from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional, Union

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ProjectBTC"
    database_path: Path = PROJECT_ROOT / "data" / "projectbtc.sqlite3"

    upbit_server_url: str = "https://api.upbit.com"
    upbit_access_key: Optional[str] = None
    upbit_secret_key: Optional[str] = None
    request_timeout_sec: int = 10
    request_delay_sec: float = 0.13
    user_agent: str = "ProjectBTC/0.1"

    live_trading: bool = False
    paper_trading: bool = False
    start_enabled: bool = False
    markets: str = "KRW-BTC,KRW-ETH,KRW-XRP"
    candle_unit: str = "minutes10"
    run_interval_minutes: int = 10
    run_offset_minutes: int = 2
    default_strategy_profile: str = "trend_rsi_v1"
    strategy_profiles: str = ""
    timezone: str = "Asia/Seoul"

    starting_capital_krw: int = 30000
    max_total_capital_krw: int = 100000
    order_krw: int = 5000
    min_order_krw: int = 5000
    max_position_krw_per_market: int = 15000
    daily_loss_limit_krw: int = 2000

    trend_sma_fast: int = 20
    trend_sma_slow: int = 60
    rsi_period: int = 14
    rsi_buy_min: float = 38
    rsi_buy_max: float = 58
    rsi_sell: float = 72
    stop_loss_pct: float = 5
    fee_rate: float = 0.0005
    candle_count: int = 200

    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None

    @property
    def market_list(self) -> list[str]:
        return [item.strip().upper() for item in self.markets.split(",") if item.strip()]

    @property
    def strategy_profile_map(self) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for item in self.strategy_profiles.split(","):
            if ":" not in item:
                continue
            market, profile = item.split(":", maxsplit=1)
            market = market.strip().upper()
            profile = profile.strip()
            if market and profile:
                mapping[market] = profile
        return mapping

    @field_validator("database_path", mode="before")
    @classmethod
    def resolve_database_path(cls, value: Union[str, Path]) -> Path:
        path = Path(value)
        if not path.is_absolute():
            return PROJECT_ROOT / path
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
