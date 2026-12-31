"""Main High-DPI Windows Tkinter Inventory & Stock Threshold Alert Studio shell."""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Optional

from src.core.inventory_db import InventoryDatabase
from src.core.inventory_engine import InventoryEngine
from src.core.purchase_order_engine import PurchaseOrderEngine
from src.core.threshold_alert_engine import ThresholdAlertEngine
from src.gui import styles
from src.gui.components.kpi_strip import KpiStrip
from src.gui.components.toolbar import StudioToolbar
from src.utils.config import (
    get_audio_alert_cooldown_sec,
    get_db_path,
    get_default_currency_symbol,
    get_monitor_interval_sec,
)
from src.utils.logger import get_logger, setup_logger


def resolve_asset_path(relative_path: str) -> Path:
    """Resolve bundled PyInstaller (_MEIPASS) or source-tree asset paths safely."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent))
    return base / relative_path


class InventoryStudioApp:
    """Root application controller for Small Business Inventory & Stock Threshold Alert System."""

    def __init__(
        self,
        root: tk.Tk,
        db_path: Optional[Path] = None,
    ) -> None:
        self.root = root
        self.logger = (
            setup_logger(db_path.parent / "app.log")
            if db_path is not None
            else get_logger()
        )
        self.currency_symbol = get_default_currency_symbol()
        self.monitor_interval_ms = get_monitor_interval_sec() * 1000

        self.db = InventoryDatabase(db_path or get_db_path())
        self.engine = InventoryEngine(self.db)
        self.alert_engine = ThresholdAlertEngine(
            self.db, cooldown_sec=get_audio_alert_cooldown_sec()
        )
        self.po_engine = PurchaseOrderEngine()
        self._audio_muted = self.db.get_setting("audio_muted", "0") == "1"
        self._monitor_after_id: Optional[str] = None

        self._configure_window()
        styles.apply_studio_theme(self.root)
        self._build_layout()
        self.refresh_all(trigger_audio=False)

    def _configure_window(self) -> None:
        self.root.title("Small Business Inventory & Stock Threshold Alert System")
        self.root.geometry("1360x860")
        self.root.minsize(1100, 720)
        icon_path = resolve_asset_path("assets/app_icon.ico")
        if icon_path.exists():
            try:
                self.root.iconbitmap(default=str(icon_path))
            except tk.TclError:
                pass
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_layout(self) -> None:
        self.toolbar = StudioToolbar(
            self.root,
            on_check_alerts=self.check_alerts_now,
            on_toggle_mute=self.on_toggle_mute,
            on_seed_demo=self.on_seed_demo,
            on_import_csv=self.on_import_csv,
            on_export_valuation=self.on_export_valuation,
            on_export_movements=self.on_export_movements,
            on_export_json=self.on_export_json,
            initial_muted=self._audio_muted,
        )
        self.toolbar.pack(fill="x", padx=12, pady=(10, 6))

        self.kpi_strip = KpiStrip(self.root, currency_symbol=self.currency_symbol)
        self.kpi_strip.pack(fill="x", padx=12, pady=(4, 8))

        self.status_var = tk.StringVar(value="Ready • Offline SQLite Inventory Vault")
        status_bar = tk.Frame(
            self.root,
            bg=styles.BG_PANEL,
            highlightthickness=1,
            highlightbackground=styles.BORDER_COLOR,
            padx=12,
            pady=4,
        )
        status_bar.pack(fill="x", side="bottom")
        tk.Label(
            status_bar,
            textvariable=self.status_var,
            bg=styles.BG_PANEL,
            fg=styles.TEXT_MUTED,
            font=styles.FONT_SMALL,
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

    def set_status(self, message: str) -> None:
        self.status_var.set(message)
        self.logger.info(message)

    def refresh_all(self, trigger_audio: bool = False) -> None:
        summary = self.engine.compute_summary()
        drafts = self.po_engine.generate_restock_drafts(self.db)
        self.kpi_strip.update_kpis(summary, pending_po_count=len(drafts))
        if trigger_audio:
            self.alert_engine.evaluate_thresholds(
                trigger_audio=True, muted=self._audio_muted
            )

    def check_alerts_now(self) -> None:
        res = self.alert_engine.evaluate_thresholds(
            trigger_audio=True, muted=self._audio_muted
        )
        self.refresh_all(trigger_audio=False)
        self.set_status(
            f"Threshold check complete: {len(res['out_of_stock_items'])} out of stock, "
            f"{len(res['low_stock_items'])} low stock."
        )

    def on_toggle_mute(self, muted: bool) -> None:
        self._audio_muted = muted
        self.db.set_setting("audio_muted", "1" if muted else "0")
        self.set_status("Audio alerts muted." if muted else "Audio alerts enabled.")

    def on_seed_demo(self) -> None:
        self.set_status("Demo store seeding ready.")

    def on_import_csv(self) -> None:
        self.set_status("CSV import ready.")

    def on_export_valuation(self) -> None:
        self.set_status("Valuation export ready.")

    def on_export_movements(self) -> None:
        self.set_status("Movements export ready.")

    def on_export_json(self) -> None:
        self.set_status("JSON snapshot export ready.")

    def on_close(self) -> None:
        if self._monitor_after_id is not None:
            try:
                self.root.after_cancel(self._monitor_after_id)
            except tk.TclError:
                pass
            self._monitor_after_id = None
        try:
            self.db.close()
        except Exception as exc:
            messagebox.showerror("Database Close Warning", str(exc))
        self.root.destroy()
