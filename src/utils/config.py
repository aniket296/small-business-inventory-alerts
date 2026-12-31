"""Environment configuration loader, studio storage paths, and exact Decimal currency helpers."""

from __future__ import annotations

import os
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Union

from dotenv import load_dotenv

# Load .env from current working directory or project root if present
load_dotenv()

MONEY_QUANT = Decimal("0.01")
APP_DIR_NAME = ".local_inventory_alerts"


def get_app_data_dir(base_dir: Path | None = None) -> Path:
    """Return and ensure the local studio data directory (~/.local_inventory_alerts/)."""
    root = base_dir if base_dir is not None else (Path.home() / APP_DIR_NAME)
    root.mkdir(parents=True, exist_ok=True)
    return root


def get_exports_dir(base_dir: Path | None = None) -> Path:
    """Return and ensure the exports subdirectory inside the local studio directory."""
    exports_dir = get_app_data_dir(base_dir) / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)
    return exports_dir


def get_db_filename() -> str:
    """Return configured SQLite database filename."""
    return os.getenv("INVENTORY_DB_FILENAME", "inventory.db").strip() or "inventory.db"


def get_db_path(base_dir: Path | None = None) -> Path:
    """Return full path to the local SQLite inventory database."""
    return get_app_data_dir(base_dir) / get_db_filename()


def get_log_path(base_dir: Path | None = None) -> Path:
    """Return full path to the rotating application log file."""
    return get_app_data_dir(base_dir) / "app.log"


def get_log_level() -> str:
    """Return configured log level string (e.g. INFO, DEBUG)."""
    level = os.getenv("APP_LOG_LEVEL", "INFO").strip().upper()
    return level if level in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"} else "INFO"


def get_monitor_interval_sec() -> int:
    """Return periodic threshold check interval in seconds (minimum 5s)."""
    raw = os.getenv("MONITOR_INTERVAL_SEC", "15").strip()
    try:
        val = int(raw)
        return max(val, 5)
    except ValueError:
        return 15


def get_audio_alert_cooldown_sec() -> int:
    """Return minimum cooldown in seconds between audio alert chimes (minimum 0s)."""
    raw = os.getenv("AUDIO_ALERT_COOLDOWN_SEC", "60").strip()
    try:
        val = int(raw)
        return max(val, 0)
    except ValueError:
        return 60


def get_default_currency_symbol() -> str:
    """Return configured display currency symbol (default '$')."""
    sym = os.getenv("DEFAULT_CURRENCY_SYMBOL", "$").strip()
    return sym or "$"


def quantize_money(val: Union[Decimal, str, int]) -> Decimal:
    """Quantize a Decimal, string, or integer monetary value to 2 decimal places (ROUND_HALF_UP)."""
    if isinstance(val, Decimal):
        dec = val
    elif isinstance(val, int):
        dec = Decimal(val)
    elif isinstance(val, str):
        cleaned = val.strip().replace(",", "")
        for prefix in ("$", "€", "£", "₹", "¥"):
            if cleaned.startswith(prefix):
                cleaned = cleaned[len(prefix) :].strip()
        if not cleaned:
            dec = Decimal("0.00")
        else:
            try:
                dec = Decimal(cleaned)
            except InvalidOperation as exc:
                raise ValueError(f"Invalid monetary value: {val!r}") from exc
    else:
        try:
            dec = Decimal(str(val))
        except InvalidOperation as exc:
            raise ValueError(f"Invalid monetary value: {val!r}") from exc

    return dec.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def format_money(amount: Union[Decimal, str, int], symbol: str | None = None) -> str:
    """Format an exact Decimal amount with thousands separators and currency symbol."""
    sym = get_default_currency_symbol() if symbol is None else symbol
    quantized = quantize_money(amount)
    if quantized < Decimal("0.00"):
        return f"-{sym}{abs(quantized):,.2f}"
    return f"{sym}{quantized:,.2f}"
