"""Trading bot package for Binance USDT-M Futures Testnet.

Layered design:

* :mod:`bot.client`         — signed REST transport to the testnet.
* :mod:`bot.orders`         — turns validated input into an order + result.
* :mod:`bot.validators`     — pure input validation (no network).
* :mod:`bot.logging_config` — central file + console logging.
"""

__version__ = "1.0.0"
