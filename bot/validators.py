"""Input validation — pure functions, no network access.

Every order parameter is checked here *before* any client is constructed or
any API call is made. On bad input a :class:`ValidationError` is raised with a
specific, human-readable reason.

Supported order types: MARKET, LIMIT, and TWAP (a client-side strategy that
splits a quantity into ``slices`` market orders spaced ``interval`` seconds
apart).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

VALID_SIDES = {"BUY", "SELL"}
VALID_TYPES = {"MARKET", "LIMIT", "TWAP"}

_MIN_SYMBOL_LEN = 2
_MAX_SYMBOL_LEN = 30
_MAX_SLICES = 100


class ValidationError(Exception):
    """Raised when user-supplied order parameters are invalid."""


@dataclass
class ValidatedOrder:
    """Normalised, validated order parameters passed to the order layer."""

    symbol: str
    side: str
    order_type: str
    quantity: float
    price: Optional[float] = None
    slices: Optional[int] = None       # TWAP only
    interval: Optional[float] = None   # TWAP only (seconds between slices)


def validate_order_params(
    symbol: str,
    side: str,
    order_type: str,
    quantity: float,
    price: Optional[float] = None,
    slices: Optional[int] = None,
    interval: Optional[float] = None,
) -> ValidatedOrder:
    """Validate and normalise raw CLI input.

    Returns a :class:`ValidatedOrder` on success; raises
    :class:`ValidationError` with a clear message otherwise.
    """
    # --- symbol ---------------------------------------------------------
    if symbol is None or not str(symbol).strip():
        raise ValidationError("Symbol is required (e.g. BTCUSDT).")
    symbol = str(symbol).strip().upper()
    if not symbol.isalnum() or not (_MIN_SYMBOL_LEN <= len(symbol) <= _MAX_SYMBOL_LEN):
        raise ValidationError(
            f"Invalid symbol '{symbol}'. Use {_MIN_SYMBOL_LEN}-{_MAX_SYMBOL_LEN} "
            "alphanumeric characters, e.g. BTCUSDT."
        )

    # --- side -----------------------------------------------------------
    side = str(side).strip().upper()
    if side not in VALID_SIDES:
        raise ValidationError(f"Invalid side '{side}'. Must be BUY or SELL.")

    # --- order type -----------------------------------------------------
    order_type = str(order_type).strip().upper()
    if order_type not in VALID_TYPES:
        raise ValidationError(
            f"Invalid order type '{order_type}'. Must be MARKET, LIMIT or TWAP."
        )

    # --- quantity -------------------------------------------------------
    try:
        quantity = float(quantity)
    except (TypeError, ValueError):
        raise ValidationError(f"Quantity must be a number, got '{quantity}'.")
    if quantity <= 0:
        raise ValidationError("Quantity must be greater than 0.")

    # --- price (conditional) -------------------------------------------
    if order_type == "LIMIT":
        if price is None:
            raise ValidationError(
                "Price is required for LIMIT orders. "
                "Supply --price with a value greater than 0."
            )
        try:
            price = float(price)
        except (TypeError, ValueError):
            raise ValidationError(f"Price must be a number, got '{price}'.")
        if price <= 0:
            raise ValidationError("Price must be greater than 0 for LIMIT orders.")
    else:  # MARKET or TWAP (TWAP places market slices)
        if price is not None:
            raise ValidationError(
                f"Price must not be supplied for {order_type} orders."
            )

    # --- TWAP-specific parameters --------------------------------------
    if order_type == "TWAP":
        if slices is None:
            raise ValidationError(
                "Slices are required for TWAP orders. "
                "Supply --slices with an integer of 2 or more."
            )
        try:
            slices = int(slices)
        except (TypeError, ValueError):
            raise ValidationError(f"Slices must be a whole number, got '{slices}'.")
        if slices < 2:
            raise ValidationError("Slices must be at least 2 for a TWAP order.")
        if slices > _MAX_SLICES:
            raise ValidationError(f"Slices must not exceed {_MAX_SLICES}.")
        if quantity / slices <= 0:
            raise ValidationError("Quantity is too small to split across the requested slices.")

        interval = 1.0 if interval is None else interval
        try:
            interval = float(interval)
        except (TypeError, ValueError):
            raise ValidationError(f"Interval must be a number, got '{interval}'.")
        if interval < 0:
            raise ValidationError("Interval must be 0 or greater (seconds).")
    else:
        if slices is not None:
            raise ValidationError("Slices are only valid for TWAP orders.")
        if interval is not None:
            raise ValidationError("Interval is only valid for TWAP orders.")

    return ValidatedOrder(
        symbol=symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        price=price,
        slices=slices,
        interval=interval,
    )
