"""Central logging configuration.

Two sinks:

* **File** (``logs/bot.log``) — always DEBUG, rotating (5 MB x 5 backups).
  Captures full request params and raw responses for auditing.
* **Console** — INFO by default, DEBUG when ``--debug`` is passed. Kept
  concise so it complements (rather than duplicates) the CLI's own output.

The design goal is "useful, not noisy": routine request/response bodies live
at DEBUG (file only), while each order produces exactly one concise INFO
milestone line, and problems surface at WARNING/ERROR.
"""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_FILE = LOG_DIR / "bot.log"

FILE_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
CONSOLE_FORMAT = "%(levelname)-8s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_configured = False


def setup_logging(debug: bool = False) -> None:
    """Configure root logging once. Safe to call multiple times.

    On repeat calls only the console verbosity is adjusted, so handlers are
    never duplicated.
    """
    global _configured

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    console_level = logging.DEBUG if debug else logging.INFO

    if _configured:
        for handler in root.handlers:
            if getattr(handler, "_is_console", False):
                handler.setLevel(console_level)
        return

    root.setLevel(logging.DEBUG)

    file_handler = logging.handlers.RotatingFileHandler(
        LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(FILE_FORMAT, DATE_FORMAT))
    root.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(console_level)
    console_handler.setFormatter(logging.Formatter(CONSOLE_FORMAT))
    console_handler._is_console = True  # type: ignore[attr-defined]
    root.addHandler(console_handler)

    # Keep third-party HTTP libraries from flooding the log file.
    for noisy in ("urllib3", "requests"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _configured = True


def get_logger(name: str) -> logging.Logger:
    """Return a named logger. Messages propagate to the root handlers
    configured in :func:`setup_logging`."""
    return logging.getLogger(name)
