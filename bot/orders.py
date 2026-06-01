"""Order placement logic.

Translates a :class:`~bot.validators.ValidatedOrder` into one or more API calls
and returns a normalised result. All API and network errors are caught here and
converted into a failed result, so the CLI layer never sees a raw exception or
stack trace.

* :func:`place_order` — a single MARKET or LIMIT order.
* :func:`place_twap`  — a TWAP strategy: ``slices`` market orders spaced
  ``interval`` seconds apart, with an aggregated result.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import requests

from bot.client import BinanceAPIError, BinanceClient
from bot.logging_config import get_logger
from bot.validators import ValidatedOrder

logger = get_logger("bot.orders")


@dataclass
class OrderResult:
    """Normalised result of a single order attempt."""

    success: bool
    symbol: str
    side: str
    order_type: str
    quantity: float
    price: Optional[float] = None
    order_id: Optional[int] = None
    status: Optional[str] = None
    executed_qty: Optional[str] = None
    avg_price: Optional[str] = None
    error: Optional[str] = None
    raw: Optional[Dict[str, Any]] = None


@dataclass
class TwapResult:
    """Aggregated result of a TWAP run made up of several slice orders."""

    success: bool
    symbol: str
    side: str
    order_type: str
    quantity: float
    slices_total: int
    slices_succeeded: int
    results: List[OrderResult] = field(default_factory=list)
    error: Optional[str] = None


def _new_order_call(client: BinanceClient, order_type: str, **kwargs) -> Dict[str, Any]:
    return client.new_order(order_type=order_type, **kwargs)


def place_order(client: BinanceClient, order: ValidatedOrder) -> OrderResult:
    """Place a single validated MARKET or LIMIT order.

    Never raises for expected failure modes (API errors, network failures);
    those are logged and returned as ``success=False`` results.
    """
    context = dict(
        symbol=order.symbol,
        side=order.side,
        order_type=order.order_type,
        quantity=order.quantity,
        price=order.price,
    )

    try:
        resp = client.new_order(
            symbol=order.symbol,
            side=order.side,
            order_type=order.order_type,
            quantity=order.quantity,
            price=order.price,
        )
    except BinanceAPIError as exc:
        logger.error("Order rejected by API: %s", exc)
        return OrderResult(success=False, error=f"API error [{exc.code}]: {exc.message}", **context)
    except requests.exceptions.Timeout:
        logger.error("Network timeout while placing order.")
        return OrderResult(success=False, error="Network timeout contacting Binance testnet.", **context)
    except requests.exceptions.ConnectionError as exc:
        logger.error("Network connection error: %s", exc)
        return OrderResult(success=False, error="Network connection error contacting Binance testnet.", **context)
    except requests.exceptions.RequestException as exc:
        logger.error("Network error while placing order: %s", exc)
        return OrderResult(success=False, error=f"Network error: {exc}", **context)
    except Exception as exc:  # noqa: BLE001 - final safety net
        logger.exception("Unexpected error while placing order.")
        return OrderResult(success=False, error=f"Unexpected error: {exc}", **context)

    order_id = resp.get("orderId")
    status = resp.get("status")
    executed_qty = resp.get("executedQty")
    avg_price = resp.get("avgPrice")

    logger.info(
        "Order confirmed: orderId=%s status=%s executedQty=%s avgPrice=%s",
        order_id, status, executed_qty, avg_price,
    )
    return OrderResult(
        success=True,
        order_id=order_id,
        status=status,
        executed_qty=executed_qty,
        avg_price=avg_price,
        raw=resp,
        **context,
    )


def _slice_quantities(total: float, slices: int) -> List[float]:
    """Split ``total`` into ``slices`` parts. Earlier slices are rounded to a
    sensible precision; the final slice absorbs any remainder so the parts sum
    back to the original total."""
    base = round(total / slices, 8)
    parts = [base] * (slices - 1)
    parts.append(round(total - base * (slices - 1), 8))
    return parts


def place_twap(client: BinanceClient, order: ValidatedOrder) -> TwapResult:
    """Execute a TWAP order: place ``order.slices`` market orders for equal
    portions of the quantity, pausing ``order.interval`` seconds between them.

    Continues through individual slice failures and reports how many succeeded.
    """
    slices = order.slices or 1
    interval = order.interval or 0.0
    quantities = _slice_quantities(order.quantity, slices)

    logger.info(
        "Starting TWAP: %s %s total_qty=%s slices=%s interval=%ss",
        order.side, order.symbol, order.quantity, slices, interval,
    )

    results: List[OrderResult] = []
    for i, qty in enumerate(quantities, start=1):
        slice_order = ValidatedOrder(
            symbol=order.symbol,
            side=order.side,
            order_type="MARKET",
            quantity=qty,
        )
        logger.info("TWAP slice %s/%s: qty=%s", i, slices, qty)
        result = place_order(client, slice_order)
        results.append(result)

        # Sleep between slices, but not after the last one.
        if i < slices and interval > 0:
            time.sleep(interval)

    succeeded = sum(1 for r in results if r.success)
    overall = succeeded == slices
    error = None if overall else f"{slices - succeeded} of {slices} slices failed."
    logger.info("TWAP complete: %s/%s slices succeeded.", succeeded, slices)

    return TwapResult(
        success=overall,
        symbol=order.symbol,
        side=order.side,
        order_type=order.order_type,
        quantity=order.quantity,
        slices_total=slices,
        slices_succeeded=succeeded,
        results=results,
        error=error,
    )
