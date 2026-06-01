# Binance Futures Testnet Trading Bot

A small, production-minded Python CLI that places **Market** and **Limit** orders on the **Binance USDT‑M Futures Testnet**. Built for a take‑home assignment to demonstrate clean API integration, a layered and reusable code structure, strict input validation, defensive error handling, and audit‑quality logging.

<p>
  <img alt="Python" src="https://img.shields.io/badge/python-3.9%2B-blue" />
  <img alt="CLI" src="https://img.shields.io/badge/interface-Typer%20CLI-informational" />
  <img alt="Network" src="https://img.shields.io/badge/exchange-Binance%20Futures%20Testnet-yellow" />
</p>

---

## Highlights

- **MARKET, LIMIT, and TWAP orders**, both **BUY** and **SELL**, on USDT‑M Futures Testnet.
- **Direct, signed REST integration** (HMAC‑SHA256, `X‑MBX‑APIKEY`) — no heavyweight SDK, so the request/response flow is fully transparent.
- **Strict input validation** that fails fast *before* any network call.
- **Layered architecture** — a clear separation between the API client, order logic, validation, and the CLI.
- **Audit‑quality logging** — full request/response bodies to a rotating file, concise milestones to the console.
- **Graceful error handling** for invalid input, API rejections, and network failures — never a raw stack trace.
- **Automatic server‑time sync** to avoid Binance `‑1021` timestamp errors out of the box.

---

## Prerequisites

| Requirement | Detail |
|---|---|
| Python | 3.9 or newer |
| Testnet account | Binance USDT‑M Futures Testnet (free, fake funds) |
| API credentials | Testnet API **Key** + **Secret** (System‑generated) |

> **Testnet only.** This bot never touches live funds. The base URL is pinned to the testnet, and the keys it uses are sandbox keys.

---

## Setup

### 1. Clone and enter the project

```bash
git clone https://github.com/sarthak070707/binance-futures-trading-bot.git
cd trading_bot
```

### 2. Create a virtual environment and install dependencies

```bash
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\Activate.ps1     # Windows (PowerShell)

pip install -r requirements.txt
```

### 3. Add your testnet credentials

Generate testnet API credentials, then create a local `.env`:

```bash
cp .env.example .env             # Windows: copy .env.example .env
```

Edit `.env`:

```dotenv
BINANCE_API_KEY=your_testnet_api_key
BINANCE_API_SECRET=your_testnet_api_secret
```

> **Security:** `.env` is git‑ignored and must never be committed. Only `.env.example` (with placeholders) is tracked.

### 4. Verify connectivity

```bash
python -c "from dotenv import load_dotenv; load_dotenv(); from bot.client import BinanceClient; print(BinanceClient().ping())"
```

A successful response looks like `{'serverTime': 1780299598625}`.

---

## Usage

The CLI takes all order parameters as options and prints a clean three‑line summary (request → response → result):

```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
```

| Option | Required | Description |
|---|---|---|
| `--symbol` | yes | Trading pair, e.g. `BTCUSDT` |
| `--side` | yes | `BUY` or `SELL` |
| `--type` | yes | `MARKET`, `LIMIT`, or `TWAP` |
| `--quantity` | yes | Order quantity (> 0) |
| `--price` | conditional | Required for `LIMIT`; must **not** be set for `MARKET`/`TWAP` |
| `--slices` | conditional | TWAP only: number of chunks (>= 2) |
| `--interval` | conditional | TWAP only: seconds between chunks (default 1.0) |
| `--debug` | no | Verbose console logging (the file always captures DEBUG) |

### Examples

```bash
# Market BUY
python cli.py --symbol BTCUSDT --side BUY  --type MARKET --quantity 0.001

# Market SELL
python cli.py --symbol ETHUSDT --side SELL --type MARKET --quantity 0.01

# Limit BUY
python cli.py --symbol BTCUSDT --side BUY  --type LIMIT  --quantity 0.001 --price 60000

# Limit SELL
python cli.py --symbol BTCUSDT --side SELL --type LIMIT  --quantity 0.001 --price 95000

# TWAP BUY (split 0.006 into 3 market chunks, 5s apart)
python cli.py --symbol BTCUSDT --side BUY  --type TWAP --quantity 0.006 --slices 3 --interval 5

# Built-in help
python cli.py --help
```

### Sample output

```
Request : BTCUSDT | BUY | MARKET | qty=0.001
Response: orderId=13673902347 | status=FILLED | executedQty=0.001 | avgPrice=73058.40
Result  : SUCCESS
```

A LIMIT order placed away from the market rests as `NEW` (unfilled), which is a valid, successful placement:

```
Request : BTCUSDT | SELL | LIMIT | qty=0.001 | price=95000.0
Response: orderId=13673905187 | status=NEW | executedQty=0 | avgPrice=0
Result  : SUCCESS
```

On failure, the response and result lines carry the reason and the process exits with a non‑zero code:

```
Response: FAILED — API error [-2019]: Margin is insufficient
Result  : FAILURE — API error [-2019]: Margin is insufficient
```

---

## Project structure

```
trading_bot/
├── bot/
│   ├── __init__.py
│   ├── client.py            # Signed REST transport (auth, signing, time sync, HTTP)
│   ├── orders.py            # Order placement logic + normalised OrderResult
│   ├── validators.py        # Pure input validation (no network)
│   └── logging_config.py    # Rotating file + console logging
├── cli.py                   # CLI entry point (parse → validate → place → print)
├── __main__.py              # Enables `python -m`
├── logs/
│   ├── sample_market_order.log   # Real testnet run (MARKET)
│   └── sample_limit_order.log    # Real testnet run (LIMIT)
├── .env.example             # Credential template (placeholders only)
├── .gitignore
├── requirements.txt
└── README.md
```

### Layer responsibilities

| Layer | File | Responsibility |
|---|---|---|
| CLI | `cli.py` | Parse and normalise input, delegate to validators then orders, format and print output. No HTTP. |
| Validation | `bot/validators.py` | Pure functions that raise `ValidationError` on bad input. No network access. |
| Orders | `bot/orders.py` | Turn a validated order into an API call; return a normalised `OrderResult`. Catches all expected failures. |
| Client | `bot/client.py` | Owns credentials, base URL, HMAC‑SHA256 signing, server‑time sync, timeouts, and transport. The only module that touches the network. |
| Logging | `bot/logging_config.py` | Central rotating file handler + console handler. |

This separation keeps the order layer easy to extend. The **TWAP** strategy (bonus) lives entirely in `orders.place_twap`, which reuses `place_order` for each slice — no client changes were needed, demonstrating the reusability of the layers.

---

## Validation rules

| Field | Rule |
|---|---|
| `symbol` | Non‑empty, alphanumeric, 2–30 chars; normalised to uppercase |
| `side` | `BUY` or `SELL` (case‑insensitive) |
| `type` | `MARKET`, `LIMIT`, or `TWAP` (case‑insensitive) |
| `quantity` | Numeric, strictly greater than 0 |
| `price` | Required and > 0 for `LIMIT`; rejected for `MARKET`/`TWAP` |
| `slices` | TWAP only: integer >= 2; rejected otherwise |
| `interval` | TWAP only: number >= 0 seconds (default 1.0) |

All validation runs **before** the client is constructed or any request is sent. Invalid input exits with code `1` and a specific, human‑readable message — never a traceback.

---

## Error handling

The bot distinguishes three failure categories and reports each cleanly:

1. **Invalid input** — caught in `validators.py`; no API call is made.
2. **API errors** — Binance error codes/messages are surfaced (e.g. `-1121` invalid symbol, `-2019` insufficient margin).
3. **Network failures** — timeouts and connection errors are caught and described.

Each maps to a clear message, a logged entry, and a non‑zero exit code. A final safety‑net catch ensures no unexpected exception ever reaches the user as a raw stack trace.

---

## Logging

- **File:** `logs/bot.log` — rotating (5 MB × 5 backups), level `DEBUG`. Captures full request parameters and raw API responses for auditing. API keys and signatures are never logged.
- **Console:** level `INFO` by default, `DEBUG` with `--debug`. Kept concise so it complements the CLI output rather than duplicating it.
- **Philosophy:** *useful, not noisy* — one concise milestone line per order at `INFO`, with full bodies relegated to `DEBUG`.

Example (file):

```
2026-06-01 13:10:36 | INFO     | bot.client | Submitting MARKET BUY order: BTCUSDT qty=0.001
2026-06-01 13:10:37 | DEBUG    | bot.client | Response /fapi/v1/order: { ...full Binance response... }
2026-06-01 13:10:37 | INFO     | bot.orders | Order confirmed: orderId=13673902347 status=NEW executedQty=0.0000 avgPrice=0.00
```

The committed `logs/sample_market_order.log` and `logs/sample_limit_order.log` are real testnet runs with genuine `orderId`s. The live `bot.log` and its rotated backups are git‑ignored.

---

## API reference

All requests target the Binance USDT‑M Futures Testnet:

| Endpoint | Method | Purpose |
|---|---|---|
| `/fapi/v1/ping` | GET | Connectivity check |
| `/fapi/v1/time` | GET | Server time (used for clock sync) |
| `/fapi/v1/order` | POST (signed) | Place a new order |

**Authentication:** the API key is sent in the `X‑MBX‑APIKEY` header; every signed request appends `timestamp` and `recvWindow`, then an HMAC‑SHA256 `signature` computed over the full query string.

---

## Bonus: TWAP orders

A third order type, **TWAP** (Time‑Weighted Average Price), is implemented as the optional bonus. Rather than relying on an exchange‑side order type, TWAP is a client‑side strategy: the requested quantity is split into `--slices` equal chunks, each placed as a MARKET order, with `--interval` seconds between them. This averages the entry over time and reuses the same order path as a normal market order.

```bash
# Split 0.006 BTC into 3 market orders, 5 seconds apart
python cli.py --symbol BTCUSDT --side BUY --type TWAP --quantity 0.006 --slices 3 --interval 5
```

Each slice is logged and reported individually, and the run reports how many of the slices succeeded. A failure in one slice does not abort the rest — the bot continues and surfaces a partial‑success summary.

> **Note on conditional orders.** Binance migrated USDⓈ‑M Futures conditional orders (Stop‑Limit, OCO, etc.) to a separate Algo Order service in December 2025; the standard `/fapi/v1/order` endpoint now rejects them with error `-4120`. TWAP was chosen for the bonus because it is implemented purely client‑side and therefore works against the standard order endpoint.

## Assumptions & notes

1. **Testnet only.** The base URL is pinned to `https://testnet.binancefuture.com`; there is no code path to mainnet.
2. **Credentials via environment / `.env`.** No secrets manager is used or needed at this scope.
3. **Precision is the user's responsibility.** Quantity/price are sent as provided; if the exchange rejects on a filter, the error is surfaced verbatim rather than silently rounded.
4. **`NEW` is success.** A LIMIT order resting unfilled (or a MARKET order accepted against an unfunded testnet wallet) returns `status=NEW`; the placement still succeeded.
5. **Endpoint migration.** Binance has been consolidating its futures testnet into a "Demo Trading" environment. If testnet keys ever fail authentication against `testnet.binancefuture.com`, switch `DEFAULT_BASE_URL` in `bot/client.py` to `https://demo-fapi.binance.com`.

---

## Quick test checklist

```bash
# 1. Place a MARKET order
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001

# 2. Place a LIMIT order
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.001 --price 95000

# 3. Trigger validation (no network call expected)
python cli.py --symbol BTCUSDT --side BUY --type LIMIT --quantity 0.001

# 4. Inspect the audit log
cat logs/bot.log
```
