from __future__ import annotations

import hashlib
import time
import uuid
from decimal import Decimal
from typing import Any, Optional, Union
from urllib.parse import unquote, urlencode

import jwt
import requests

from .config import Settings
from .db import Database


class UpbitAPIError(RuntimeError):
    def __init__(self, status_code: int, name: str, message: str):
        super().__init__(f"Upbit API error {status_code} {name}: {message}")
        self.status_code = status_code
        self.name = name
        self.message = message


class UpbitClient:
    def __init__(self, settings: Settings, db: Optional[Database] = None):
        self.settings = settings
        self.db = db
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": settings.user_agent})

    @property
    def has_credentials(self) -> bool:
        return bool(self.settings.upbit_access_key and self.settings.upbit_secret_key)

    def _jwt_headers(self, params: Optional[dict[str, Any]] = None) -> dict[str, str]:
        if not self.settings.upbit_access_key or not self.settings.upbit_secret_key:
            raise RuntimeError("Upbit API credentials are not configured.")

        payload: dict[str, Any] = {
            "access_key": self.settings.upbit_access_key,
            "nonce": str(uuid.uuid4()),
        }

        clean_params = {key: value for key, value in (params or {}).items() if value is not None}
        if clean_params:
            query_string = unquote(urlencode(clean_params, doseq=True))
            query_hash = hashlib.sha512(query_string.encode()).hexdigest()
            payload["query_hash"] = query_hash
            payload["query_hash_alg"] = "SHA512"

        token = jwt.encode(payload, self.settings.upbit_secret_key, algorithm="HS256")
        return {"Authorization": f"Bearer {token}"}

    def request(
        self,
        method: str,
        path: str,
        params: Optional[dict[str, Any]] = None,
        auth: bool = False,
    ) -> Any:
        time.sleep(self.settings.request_delay_sec)
        url = f"{self.settings.upbit_server_url.rstrip('/')}{path}"
        clean_params = {key: value for key, value in (params or {}).items() if value is not None}
        headers = self._jwt_headers(clean_params) if auth else {}

        started = time.monotonic()
        response = self.session.request(
            method=method,
            url=url,
            params=clean_params if method.upper() == "GET" else None,
            json=clean_params if method.upper() != "GET" else None,
            headers=headers,
            timeout=self.settings.request_timeout_sec,
        )
        elapsed_ms = round((time.monotonic() - started) * 1000, 2)

        if self.db and (auth or response.status_code >= 400):
            self.db.log_event(
                "debug",
                "upbit_api",
                f"{method.upper()} {path} {response.status_code}",
                {
                    "path": path,
                    "status_code": response.status_code,
                    "elapsed_ms": elapsed_ms,
                    "remaining_req": response.headers.get("remaining-req"),
                },
            )

        if response.status_code >= 400:
            try:
                error = response.json().get("error", {})
            except ValueError:
                error = {}
            raise UpbitAPIError(
                response.status_code,
                str(error.get("name") or "unknown"),
                str(error.get("message") or response.text),
            )

        if not response.content:
            return None
        return response.json()

    def get_markets(self) -> list[dict[str, Any]]:
        return self.request("GET", "/v1/market/all", {"isDetails": "true"}, auth=False)

    def get_ticker(self, markets: list[str]) -> list[dict[str, Any]]:
        if not markets:
            return []
        return self.request("GET", "/v1/ticker", {"markets": ",".join(markets)}, auth=False)

    def get_daily_candles(self, market: str, count: int = 140) -> list[dict[str, Any]]:
        return self.request("GET", "/v1/candles/days", {"market": market, "count": count}, auth=False)

    def get_minute_candles(self, market: str, unit: int = 60, count: int = 200) -> list[dict[str, Any]]:
        return self.request("GET", f"/v1/candles/minutes/{unit}", {"market": market, "count": count}, auth=False)

    def get_accounts(self) -> list[dict[str, Any]]:
        return self.request("GET", "/v1/accounts", auth=True)

    def create_market_buy(self, market: str, krw_amount: Union[int, float]) -> dict[str, Any]:
        return self.request(
            "POST",
            "/v1/orders",
            {
                "market": market,
                "side": "bid",
                "price": str(int(krw_amount)),
                "ord_type": "price",
            },
            auth=True,
        )

    def create_market_sell(self, market: str, volume: float) -> dict[str, Any]:
        return self.request(
            "POST",
            "/v1/orders",
            {
                "market": market,
                "side": "ask",
                "volume": format_decimal(volume),
                "ord_type": "market",
            },
            auth=True,
        )

    def get_order(self, order_uuid: str) -> dict[str, Any]:
        return self.request("GET", "/v1/order", {"uuid": order_uuid}, auth=True)


def format_decimal(value: float) -> str:
    decimal = Decimal(str(value)).normalize()
    return format(decimal, "f")


def parse_order_fill(
    order: dict[str, Any],
    fallback_price: float,
    fallback_gross_krw: Optional[float] = None,
) -> dict[str, Optional[Union[float, str]]]:
    trades = order.get("trades") or []
    executed_volume = float(order.get("executed_volume") or 0)
    paid_fee = float(order.get("paid_fee") or 0)

    trade_funds = 0.0
    for trade in trades:
        if trade.get("funds") is not None:
            trade_funds += float(trade["funds"])
        elif trade.get("price") is not None and trade.get("volume") is not None:
            trade_funds += float(trade["price"]) * float(trade["volume"])

    gross_krw = trade_funds or fallback_gross_krw or 0.0
    avg_price = gross_krw / executed_volume if executed_volume > 0 and gross_krw > 0 else fallback_price

    status = order.get("state") or "unknown"
    if status == "cancel" and executed_volume > 0:
        status = "partial_filled_cancelled"

    return {
        "exchange_uuid": order.get("uuid"),
        "status": status,
        "avg_price": avg_price,
        "executed_volume": executed_volume,
        "gross_krw": gross_krw,
        "paid_fee": paid_fee,
    }
