"""Main High-DPI Windows Tkinter Inventory & Stock Threshold Alert Studio application."""

from __future__ import annotations

import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional

from src.core.demo_seeder import seed_demo_store
from src.core.inventory_db import InventoryDatabase
from src.core.inventory_engine import InventoryEngine
from src.core.purchase_order_engine import PurchaseOrderEngine
from src.core.report_exporter import (
    export_inventory_json,
    export_movements_csv,
    export_purchase_order_csv,
    export_purchase_order_txt,
    export_valuation_csv,
    import_products_csv,
)
from src.core.threshold_alert_engine import ThresholdAlertEngine
from src.gui import styles
from src.gui.components.inventory_tabs import InventoryTabsWorkspace
from src.gui.components.kpi_strip import KpiStrip
from src.gui.components.stock_charts import StockChartsPanel
from src.gui.components.toolbar import StudioToolbar
from src.models.inventory_models import (
    AlertEvent,
    MovementType,
    ProductItem,
    PurchaseOrderDraft,
    StockStatus,
    Supplier,
)
from src.utils.config import (
    get_audio_alert_cooldown_sec,
    get_db_path,
    get_default_currency_symbol,
    get_exports_dir,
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
        start_monitor: bool = True,
    ) -> None:
        self.root = root
        self.logger = (
            setup_logger(db_path.parent / "app.log")
            if db_path is not None
            else get_logger()
        )
        self.currency_symbol = get_default_currency_symbol()
        self.monitor_interval_ms = get_monitor_interval_sec() * 1000
        self._exports_base = db_path.parent if db_path is not None else None

        self.db = InventoryDatabase(db_path or get_db_path())
        self.engine = InventoryEngine(self.db)
        self.alert_engine = ThresholdAlertEngine(
            self.db, cooldown_sec=get_audio_alert_cooldown_sec()
        )
        self.po_engine = PurchaseOrderEngine()
        self._audio_muted = self.db.get_setting("audio_muted", "0") == "1"
        self._monitor_after_id: Optional[str] = None
        self._banner_visible = False

        self._configure_window()
        styles.apply_studio_theme(self.root)
        self._build_layout()
        self.refresh_all(trigger_audio=False)

        if start_monitor:
            self._schedule_periodic_monitor()

    def _configure_window(self) -> None:
        self.root.title("Small Business Inventory & Stock Threshold Alert System")
        self.root.geometry("1380x880")
        self.root.minsize(1120, 740)
        icon_path = resolve_asset_path("assets/app_icon.ico")
        if icon_path.exists():
            try:
                self.root.iconbitmap(default=str(icon_path))
            except tk.TclError:
                pass
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_layout(self) -> None:
        # 1. Top Studio Toolbar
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

        # 2. Persistent Low-Stock / Out-of-Stock Alert Banner (packed dynamically when active)
        self.alert_banner = tk.Frame(
            self.root,
            bg=styles.ACCENT_AMBER,
            padx=12,
            pady=6,
        )
        self.banner_label = tk.Label(
            self.alert_banner,
            text="",
            bg=styles.ACCENT_AMBER,
            fg="#121110",
            font=(styles.FONT_FAMILY, 9, "bold"),
            anchor="w",
        )
        self.banner_label.pack(side="left", fill="x", expand=True)

        self.banner_btn = ttk.Button(
            self.alert_banner,
            text="View Alerts & POs →",
            command=self._jump_to_alerts_tab,
        )
        self.banner_btn.pack(side="right", padx=(8, 0))

        # 3. Upper Metrics: 5-Card Retail KPI Strip
        self.kpi_strip = KpiStrip(self.root, currency_symbol=self.currency_symbol)
        self.kpi_strip.pack(fill="x", padx=12, pady=(4, 6))

        # 4. Middle: Pure-Tkinter Stock Health & Restock Urgency Charts
        self.stock_charts = StockChartsPanel(self.root)
        self.stock_charts.pack(fill="x", padx=12, pady=(0, 6))

        # 5. Bottom Workspace: 5-Tab Notebook
        self.tabs = InventoryTabsWorkspace(
            self.root,
            currency_symbol=self.currency_symbol,
            on_apply_movement=self.on_apply_movement,
            on_add_product=self.on_add_product,
            on_ack_alert=self.on_ack_alert,
            on_ack_all_alerts=self.on_ack_all_alerts,
            on_export_po_csv=self.on_export_po_csv,
            on_export_po_txt=self.on_export_po_txt,
            on_add_supplier=self.on_add_supplier,
            on_delete_supplier=self.on_delete_supplier,
        )
        self.tabs.pack(fill="both", expand=True, padx=12, pady=(0, 6))

        # 6. Bottom Status Bar
        self.status_var = tk.StringVar(
            value="Ready • Offline ACID SQLite Vault • Periodic Threshold Monitor Active"
        )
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

    # ------------------------------------------------------------------
    # Visual Banner & Periodic Threshold Monitor
    # ------------------------------------------------------------------
    def _update_alert_banner(self, active_alerts: list[AlertEvent]) -> None:
        if not active_alerts:
            if self._banner_visible:
                self.alert_banner.pack_forget()
                self._banner_visible = False
            return

        out_alerts = [a for a in active_alerts if a.severity == StockStatus.OUT_OF_STOCK]
        low_alerts = [a for a in active_alerts if a.severity == StockStatus.LOW_STOCK]

        if out_alerts:
            bg = styles.ACCENT_CRIMSON
            fg = styles.TEXT_PRIMARY
            msg = (
                f"🚨 CRITICAL STOCKOUT ALERT: {len(out_alerts)} SKU(s) OUT OF STOCK "
                f"and {len(low_alerts)} SKU(s) LOW STOCK — immediate restock PO ready."
            )
        else:
            bg = styles.ACCENT_AMBER
            fg = "#121110"
            msg = (
                f"⚠️ LOW-STOCK THRESHOLD WARNING: {len(low_alerts)} SKU(s) at or below "
                f"reorder point — review Auto-Restock Purchase Orders."
            )

        self.alert_banner.configure(bg=bg)
        self.banner_label.configure(text=msg, bg=bg, fg=fg)
        if not self._banner_visible:
            self.alert_banner.pack(
                fill="x", padx=12, pady=(0, 6), before=self.kpi_strip
            )
            self._banner_visible = True

    def _jump_to_alerts_tab(self) -> None:
        self.tabs.select_alerts_tab()

    def _schedule_periodic_monitor(self) -> None:
        self._monitor_after_id = self.root.after(
            self.monitor_interval_ms, self._periodic_monitor_tick
        )

    def _periodic_monitor_tick(self) -> None:
        try:
            res = self.alert_engine.evaluate_thresholds(
                trigger_audio=True, muted=self._audio_muted
            )
            self._update_alert_banner(res["active_alerts"])
            if res["new_alerts"]:
                self.refresh_all(trigger_audio=False)
                self.set_status(
                    f"Monitor detected {len(res['new_alerts'])} new threshold alert(s)."
                )
        except Exception as exc:
            self.logger.error("Periodic threshold check failed: %s", exc)
        finally:
            self._schedule_periodic_monitor()

    # ------------------------------------------------------------------
    # Refresh & State Synchronization
    # ------------------------------------------------------------------
    def set_status(self, message: str) -> None:
        self.status_var.set(message)
        self.logger.info(message)

    def refresh_all(self, trigger_audio: bool = False, evaluate: bool = False) -> None:
        if evaluate or trigger_audio:
            self.alert_engine.evaluate_thresholds(
                trigger_audio=trigger_audio, muted=self._audio_muted
            )
        active_alerts = self.db.list_alert_events(unacknowledged_only=True)
        summary = self.engine.compute_summary()
        products = self.db.list_products(active_only=True)
        alerts = self.db.list_alert_events(unacknowledged_only=False, limit=200)
        drafts = self.po_engine.generate_restock_drafts(self.db)
        movements = self.db.list_movements(limit=500)
        suppliers = self.db.list_suppliers()
        forecasts = self.alert_engine.compute_runout_forecasts(window_days=30)

        self._update_alert_banner(active_alerts)
        self.kpi_strip.update_kpis(summary, pending_po_count=len(drafts))
        self.stock_charts.update_charts(summary, products)
        self.tabs.refresh_all_tabs(
            products=products,
            alerts=alerts,
            drafts=drafts,
            movements=movements,
            suppliers=suppliers,
            forecasts=forecasts,
            summary=summary,
        )

    # ------------------------------------------------------------------
    # Inventory & Alert Actions
    # ------------------------------------------------------------------
    def check_alerts_now(self) -> None:
        self.alert_engine.reset_cooldown()
        res = self.alert_engine.evaluate_thresholds(
            trigger_audio=True, muted=self._audio_muted
        )
        self.refresh_all(trigger_audio=False)
        self.set_status(
            f"Threshold scan complete: {len(res['out_of_stock_items'])} out of stock, "
            f"{len(res['low_stock_items'])} low stock, "
            f"{len(res['active_alerts'])} active alert(s)."
        )

    def on_toggle_mute(self, muted: bool) -> None:
        self._audio_muted = muted
        self.db.set_setting("audio_muted", "1" if muted else "0")
        self.set_status("Audio alerts muted." if muted else "Audio alerts enabled.")

    def on_apply_movement(
        self, sku: str, movement_type: MovementType, quantity: int, reference: str
    ) -> None:
        try:
            updated, mov = self.engine.record_stock_movement(
                sku=sku,
                movement_type=movement_type,
                quantity=quantity,
                reference=reference,
                notes="Quick-Adjust Desk Entry",
            )
        except ValueError as exc:
            messagebox.showerror("Movement Blocked", str(exc))
            self.set_status(f"Blocked movement on {sku}: {exc}")
            return

        trigger_audio = (
            movement_type
            in (MovementType.STOCK_OUT, MovementType.DAMAGED, MovementType.ADJUSTMENT)
            and updated.qty_on_hand <= updated.reorder_point
        )
        if trigger_audio:
            self.alert_engine.reset_cooldown()

        self.refresh_all(trigger_audio=trigger_audio, evaluate=trigger_audio)
        self.set_status(
            f"Recorded {mov.movement_type.value} ({mov.qty_delta:+d}) for {updated.sku} -> "
            f"Qty On Hand: {updated.qty_on_hand} ({updated.status.value})."
        )

    def on_add_product(self, product: ProductItem) -> None:
        try:
            created = self.engine.add_product(product)
        except ValueError as exc:
            messagebox.showerror("Add Product Failed", str(exc))
            return
        self.refresh_all(
            trigger_audio=(created.qty_on_hand <= created.reorder_point),
            evaluate=(created.qty_on_hand <= created.reorder_point),
        )
        self.set_status(f"Added SKU '{created.sku}' ({created.name}) with {created.qty_on_hand} unit(s).")

    def on_ack_alert(self, alert_id: int) -> None:
        if self.db.acknowledge_alert(alert_id):
            self.refresh_all(trigger_audio=False)
            self.set_status(f"Acknowledged alert #{alert_id}.")

    def on_ack_all_alerts(self) -> None:
        count = self.db.acknowledge_all_alerts()
        self.refresh_all(trigger_audio=False)
        self.set_status(f"Acknowledged {count} active alert(s).")

    def on_add_supplier(self, supplier: Supplier) -> None:
        try:
            created = self.engine.add_supplier(supplier)
        except ValueError as exc:
            messagebox.showerror("Add Supplier Failed", str(exc))
            return
        self.refresh_all(trigger_audio=False)
        self.set_status(f"Added supplier '{created.name}' (Lead time: {created.lead_time_days}d).")

    def on_delete_supplier(self, supplier_id: int) -> None:
        if not messagebox.askyesno(
            "Delete Supplier",
            "Delete selected supplier? Linked products will remain in catalog as unassigned.",
        ):
            return
        if self.db.delete_supplier(supplier_id):
            self.refresh_all(trigger_audio=False)
            self.set_status(f"Deleted supplier #{supplier_id}.")

    # ------------------------------------------------------------------
    # Demo Seeder, CSV Importer & Forensic Exporters
    # ------------------------------------------------------------------
    def on_seed_demo(self) -> None:
        if self.db.list_products(active_only=False):
            if not messagebox.askyesno(
                "Seed Demo Retail Store",
                "This will replace current inventory data with the 18-SKU demo retail store. Continue?",
            ):
                return
        stats = seed_demo_store(self.db, self.engine, self.alert_engine)
        self.refresh_all(trigger_audio=False)
        self.set_status(
            f"Demo Store seeded: {stats['suppliers_count']} suppliers, "
            f"{stats['products_count']} SKUs, {stats['movements_count']} movements, "
            f"{stats['active_alerts_count']} active alerts."
        )

    def on_import_csv(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Import Product SKUs from CSV",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
        )
        if not file_path:
            return
        try:
            result = import_products_csv(file_path, self.db, self.engine)
        except Exception as exc:
            messagebox.showerror("CSV Import Error", str(exc))
            return

        self.refresh_all(trigger_audio=False)
        msg = (
            f"Imported {result['imported_count']} SKU(s); "
            f"skipped {result['skipped_rows']} row(s)."
        )
        self.set_status(msg)
        if result["errors"]:
            preview = "\n".join(result["errors"][:6])
            messagebox.showwarning("Import Completed with Warnings", f"{msg}\n\n{preview}")
        else:
            messagebox.showinfo("CSV Import Complete", msg)

    def _default_export_dir(self) -> str:
        return str(get_exports_dir(self._exports_base))

    def on_export_valuation(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = filedialog.asksaveasfilename(
            title="Export Inventory Valuation CSV",
            initialdir=self._default_export_dir(),
            initialfile=f"inventory_valuation_{stamp}.csv",
            defaultextension=".csv",
            filetypes=[("CSV Files", "*.csv")],
        )
        if not path:
            return
        count = export_valuation_csv(self.db.list_products(active_only=True), path)
        self.set_status(f"Exported {count} SKU valuation rows to {Path(path).name}.")

    def on_export_movements(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = filedialog.asksaveasfilename(
            title="Export Stock Movement Audit CSV",
            initialdir=self._default_export_dir(),
            initialfile=f"stock_movements_{stamp}.csv",
            defaultextension=".csv",
            filetypes=[("CSV Files", "*.csv")],
        )
        if not path:
            return
        count = export_movements_csv(self.db.list_movements(), path)
        self.set_status(f"Exported {count} audit movement rows to {Path(path).name}.")

    def on_export_json(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = filedialog.asksaveasfilename(
            title="Export Full Inventory Snapshot JSON",
            initialdir=self._default_export_dir(),
            initialfile=f"inventory_snapshot_{stamp}.json",
            defaultextension=".json",
            filetypes=[("JSON Files", "*.json")],
        )
        if not path:
            return
        export_inventory_json(
            self.engine.compute_summary(),
            self.db.list_products(active_only=True),
            self.po_engine.generate_restock_drafts(self.db),
            path,
        )
        self.set_status(f"Exported full inventory JSON snapshot to {Path(path).name}.")

    def on_export_po_csv(self, draft: PurchaseOrderDraft) -> None:
        safe_name = "".join(c if c.isalnum() else "_" for c in draft.supplier_name).strip("_")
        stamp = datetime.now().strftime("%Y%m%d")
        path = filedialog.asksaveasfilename(
            title=f"Export Purchase Order CSV — {draft.supplier_name}",
            initialdir=self._default_export_dir(),
            initialfile=f"PO_{safe_name}_{stamp}.csv",
            defaultextension=".csv",
            filetypes=[("CSV Files", "*.csv")],
        )
        if not path:
            return
        count = export_purchase_order_csv(draft, path)
        self.set_status(f"Exported {count} PO line(s) for {draft.supplier_name} to {Path(path).name}.")

    def on_export_po_txt(self, draft: PurchaseOrderDraft) -> None:
        safe_name = "".join(c if c.isalnum() else "_" for c in draft.supplier_name).strip("_")
        stamp = datetime.now().strftime("%Y%m%d")
        path = filedialog.asksaveasfilename(
            title=f"Export Purchase Order Slip TXT — {draft.supplier_name}",
            initialdir=self._default_export_dir(),
            initialfile=f"PO_{safe_name}_{stamp}.txt",
            defaultextension=".txt",
            filetypes=[("Text Files", "*.txt")],
        )
        if not path:
            return
        export_purchase_order_txt(draft, path, currency_symbol=self.currency_symbol)
        self.set_status(f"Exported formatted PO slip for {draft.supplier_name} to {Path(path).name}.")

    # ------------------------------------------------------------------
    # Clean Shutdown
    # ------------------------------------------------------------------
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
            self.logger.error("Error closing SQLite database: %s", exc)
        self.root.destroy()
