"""CLI entry point for the trading bot.

Uses `Typer <https://typer.tiangolo.com/>`_ for a polished, typed command-line
interface.  The flow is:

1. Parse and normalise CLI arguments.
2. Run validation (fails fast with a clear message, no API call).
3. Initialise the :class:`~bot.client.BinanceClient`.
4. Submit the order via :func:`~bot.orders.place_order` (or
   :func:`~bot.orders.place_twap` for TWAP).
5. Print a human-readable summary and exit with the appropriate code.

Run directly::

    python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
"""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Optional

import typer
from dotenv import load_dotenv

# Auto-load .env from the project root (where this file lives).
load_dotenv(Path(__file__).resolve().parent / ".env")

from bot.client import BinanceClient, CredentialsError
from bot.logging_config import get_logger, setup_logging
from bot.orders import OrderResult, TwapResult, place_order, place_twap
from bot.validators import ValidationError, validate_order_params

app = typer.Typer(
    name="trading-bot",
    help="Place MARKET, LIMIT and TWAP orders on Binance USDT-M Futures Testnet.",
    add_completion=False,
    no_args_is_help=True,
)

logger = get_logger("cli")


# ---------------------------------------------------------------------------
# Enumerations for Typer option choices
# ---------------------------------------------------------------------------


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    TWAP = "TWAP"


# ---------------------------------------------------------------------------
# Output formatting
# ---------------------------------------------------------------------------


def _format_request(o: object) -> str:
    """Build the one-line request summary shown to the user."""
    line = f"Request : {o.symbol} | {o.side} | {o.order_type} | qty={o.quantity}"
    if getattr(o, "price", None):
        line += f" | price={o.price}"
    if getattr(o, "slices", None):
        line += f" | slices={o.slices} | interval={o.interval}s"
    return line


def _format_response(result: OrderResult) -> str:
    """Build the one-line response summary for a single order."""
    if not result.success:
        return f"Response: FAILED — {result.error}"

    parts = [f"orderId={result.order_id}"]
    if result.status:
        parts.append(f"status={result.status}")
    if result.executed_qty:
        parts.append(f"executedQty={result.executed_qty}")
    if result.avg_price:
        parts.append(f"avgPrice={result.avg_price}")

    return "Response: " + " | ".join(parts)


def _format_result(success: bool, error: Optional[str]) -> str:
    """Build the final success / failure line."""
    return "Result  : SUCCESS" if success else f"Result  : FAILURE — {error}"


# ---------------------------------------------------------------------------
# Main command
# ---------------------------------------------------------------------------


@app.command()
def submit(
    symbol: str = typer.Option(..., "--symbol", help="Trading pair symbol, e.g. BTCUSDT"),
    side: Side = typer.Option(..., "--side", help="Order side: BUY or SELL"),
    type: OrderType = typer.Option(..., "--type", help="Order type: MARKET, LIMIT or TWAP"),
    quantity: float = typer.Option(..., "--quantity", help="Order quantity (must be > 0)"),
    price: Optional[float] = typer.Option(
        None, "--price",
        help="Order price — required for LIMIT, must NOT be set for MARKET/TWAP",
    ),
    slices: Optional[int] = typer.Option(
        None, "--slices",
        help="TWAP only: number of chunks to split the order into (>= 2)",
    ),
    interval: Optional[float] = typer.Option(
        None, "--interval",
        help="TWAP only: seconds to wait between chunks (default 1.0)",
    ),
    debug: bool = typer.Option(
        False, "--debug",
        help="Enable verbose console logging (file logs always capture DEBUG)",
    ),
) -> None:
    """Place an order on the Binance USDT-M Futures Testnet."""
    setup_logging(debug=debug)

    # --- 1. Validate inputs -------------------------------------------------
    try:
        validated = validate_order_params(
            symbol=symbol,
            side=side.value,
            order_type=type.value,
            quantity=quantity,
            price=price,
            slices=slices,
            interval=interval,
        )
    except ValidationError as exc:
        typer.echo(f"Validation error: {exc}", err=True)
        logger.warning("Validation rejected: %s", exc)
        raise typer.Exit(code=1)

    typer.echo(_format_request(validated))

    # --- 2. Initialise the client -------------------------------------------
    try:
        client = BinanceClient()
    except CredentialsError as exc:
        typer.echo(f"Credentials error: {exc}", err=True)
        logger.error("Missing credentials: %s", exc)
        raise typer.Exit(code=1)

    # --- 3. Place the order -------------------------------------------------
    if validated.order_type == "TWAP":
        twap = place_twap(client, validated)
        for i, r in enumerate(twap.results, start=1):
            typer.echo(f"  Slice {i}/{twap.slices_total}: " + _format_response(r).replace("Response: ", ""))
        typer.echo(
            f"Response: {twap.slices_succeeded}/{twap.slices_total} slices placed"
        )
        typer.echo(_format_result(twap.success, twap.error))
        if not twap.success:
            raise typer.Exit(code=1)
        return

    result = place_order(client, validated)
    typer.echo(_format_response(result))
    typer.echo(_format_result(result.success, result.error))
    if not result.success:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
