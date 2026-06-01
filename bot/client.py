"""Binance USDT-M Futures **Testnet** REST client.

Direct, signed REST calls via ``requests``. This is the only module that
touches the network. Credentials come from the environment
(``BINANCE_API_KEY`` / ``BINANCE_API_SECRET``); the base URL is pinned to the
testnet so there is no code path to mainnet.

Signing follows Binance's scheme: HMAC-SHA256 over the full query string
(including ``timestamp``), sent as the ``signature`` parameter, with the API
key in the ``X-MBX-APIKEY`` header.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
import urllib.parse
from typing import Any, Dict, Optional

import requests

from bot.logging_config import get_logger

logger = get_logger("bot.client")

DEFAULT_BASE_URL = "https://testnet.binancefuture.com"
DEFAULT_TIMEOUT = 10  # seconds
DEFAULT_RECV_WINDOW = 5000  # milliseconds


class CredentialsError(Exception):
    """Raised when API credentials are missing or incomplete."""


class BinanceAPIError(Exception):
    """Raised when Binance returns an error response (e.g. -1121, -2010)."""

    def __init__(self, code: Optional[int], message: str, http_status: Optional[int] = None):
        self.code = code
        self.message = message
        self.http_status = http_status
        super().__init__(f"[{code}] {message}")


class BinanceClient:
    """Thin wrapper around the Binance Futures testnet REST API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_secret: Optional[str] = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
        recv_window: int = DEFAULT_RECV_WINDOW,
    ) -> None:
        self.api_key = api_key or os.getenv("BINANCE_API_KEY")
        self.api_secret = api_secret or os.getenv("BINANCE_API_SECRET")
        if not self.api_key or not self.api_secret:
            raise CredentialsError(
                "BINANCE_API_KEY and BINANCE_API_SECRET must be set "
                "(via environment variables or a .env file)."
            )

        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.recv_window = recv_window
        self._time_offset = 0  # serverTime - localTime, in ms

        self._session = requests.Session()
        self._session.headers.update({"X-MBX-APIKEY": self.api_key})

    # ------------------------------------------------------------------
    # Low-level helpers
    # ------------------------------------------------------------------
    def _now_ms(self) -> int:
        return int(time.time() * 1000) + self._time_offset

    def _sign(self, query: str) -> str:
        return hmac.new(
            self.api_secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256
        ).hexdigest()

    def _handle(self, resp: requests.Response, path: str) -> Dict[str, Any]:
        try:
            payload = resp.json()
        except ValueError:
            payload = {"raw": resp.text}

        is_error = resp.status_code >= 400 or (
            isinstance(payload, dict) and payload.get("code", 0) and "msg" in payload
        )
        if is_error:
            code = payload.get("code") if isinstance(payload, dict) else None
            msg = payload.get("msg") if isinstance(payload, dict) else str(payload)
            logger.error(
                "API error on %s: http=%s code=%s msg=%s",
                path, resp.status_code, code, msg,
            )
            raise BinanceAPIError(code, msg or "Unknown API error", http_status=resp.status_code)

        logger.debug("Response %s: %s", path, payload)
        return payload

    def _public_get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        logger.debug("GET %s params=%s", path, params or {})
        resp = self._session.get(url, params=params, timeout=self.timeout)
        return self._handle(resp, path)

    def _signed_request(self, method: str, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        params = dict(params)
        params["timestamp"] = self._now_ms()
        params["recvWindow"] = self.recv_window

        query = urllib.parse.urlencode(params, doseq=True)
        signature = self._sign(query)
        url = f"{self.base_url}{path}?{query}&signature={signature}"

        # params are safe to log (no secret); the signature/key are not logged.
        logger.debug("%s %s params=%s", method, path, params)
        resp = self._session.request(method, url, timeout=self.timeout)
        return self._handle(resp, path)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def sync_time(self) -> Dict[str, Any]:
        """Sync local clock with the server to avoid -1021 timestamp errors."""
        data = self._public_get("/fapi/v1/time")
        self._time_offset = int(data["serverTime"]) - int(time.time() * 1000)
        logger.debug("Time synced. offset=%sms", self._time_offset)
        return data

    def ping(self) -> Dict[str, Any]:
        """Connectivity check. Returns ``{'serverTime': ...}`` on success."""
        self._public_get("/fapi/v1/ping")
        return self.sync_time()

    def new_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: Optional[float] = None,
        time_in_force: str = "GTC",
    ) -> Dict[str, Any]:
        """Place a single order on the testnet (signed ``POST /fapi/v1/order``)."""
        if self._time_offset == 0:
            try:
                self.sync_time()
            except Exception:  # noqa: BLE001 - non-fatal; fall back to local clock
                logger.warning("Time sync failed; proceeding with local clock.")

        params: Dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "quantity": quantity,
        }
        if order_type == "LIMIT":
            params["price"] = price
            params["timeInForce"] = time_in_force

        logger.info(
            "Submitting %s %s order: %s qty=%s%s",
            order_type, side, symbol, quantity,
            f" price={price}" if price is not None else "",
        )
        return self._signed_request("POST", "/fapi/v1/order", params)
