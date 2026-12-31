"""Automated Tkinter/TTK frontend component, canvas chart, and 5-tab workspace tests."""

from __future__ import annotations

import tkinter as tk
from decimal import Decimal
from tkinter import messagebox
from typing import Iterator

import pytest

from src.core.demo_seeder import seed_demo_store
from src.core.inventory_db import InventoryDatabase
from src.core.inventory_engine import InventoryEngine
from src.core.purchase_order_engine import PurchaseOrderEngine
from src.core.threshold_alert_engine import ThresholdAlertEngine
from src.gui.components.inventory_tabs import InventoryTabsWorkspace
from src.gui.components.kpi_strip import KpiStrip
from src.gui.components.stock_charts import StockChartsPanel
from src.gui.components.toolbar import StudioToolbar
from src.gui.styles import apply_studio_theme
from src.models.inventory_models import (
    InventorySummary,
    MovementType,
    ProductItem,
    RunoutForecast,
    StockMovement,
)


@pytest.fixture
def tk_root() -> Iterator[tk.Tk]:
    root = tk.Tk()
    root.withdraw()
    apply_studio_theme(root)
    try:
        yield root
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


# ----------------------------------------------------------------------
# 2.1 Toolbar & KPI Strip
# ----------------------------------------------------------------------
def test_toolbar_controls_mute_toggle_and_callbacks(tk_root: tk.Tk) -> None:
    events: list[tuple[str, object]] = []

    tb = StudioToolbar(
        tk_root,
        on_check_alerts=lambda: events.append(("check", None)),
        on_toggle_mute=lambda m: events.append(("mute", m)),
        on_seed_demo=lambda: events.append(("seed", None)),
        on_import_csv=lambda: events.append(("import", None)),
        on_export_valuation=lambda: events.append(("val", None)),
        on_export_movements=lambda: events.append(("mov", None)),
        on_export_json=lambda: events.append(("json", None)),
        initial_muted=False,
    )
    tb.pack(fill="x")
    tk_root.update_idletasks()

    assert "ON" in str(tb.chk_audio.cget("text"))

    # Invoke primary toolbar buttons
    tb.btn_check_alerts.invoke()
    tb.btn_seed_demo.invoke()
    tb.chk_audio.invoke()
    tk_root.update_idletasks()

    assert ("check", None) in events
    assert ("seed", None) in events
    assert ("mute", True) in events
    assert "Muted" in str(tb.chk_audio.cget("text"))

    # Toggle back unmuted
    tb.chk_audio.invoke()
    assert ("mute", False) in events
    assert "ON" in str(tb.chk_audio.cget("text"))


def test_kpi_strip_all_health_states(tk_root: tk.Tk) -> None:
    kpi = KpiStrip(tk_root, currency_symbol="$")
    kpi.pack(fill="x")

    # Empty
    kpi.update_kpis(
        InventorySummary("2026-01-01", 0, 0, 0, 0, 0, 0, Decimal("0.00"), Decimal("0.00"), Decimal("0.00")),
        pending_po_count=0,
    )
    assert kpi.card_skus.value_lbl.cget("text") == "0 SKUs"
    assert kpi.card_out.sub_lbl.cget("text") == "Zero stockouts"

    # All healthy
    kpi.update_kpis(
        InventorySummary("2026-01-01", 10, 250, 10, 0, 0, 3, Decimal("1200.00"), Decimal("2500.00"), Decimal("1300.00")),
        pending_po_count=0,
    )
    assert kpi.card_valuation.value_lbl.cget("text") == "$1,200.00"
    assert kpi.card_low.value_lbl.cget("text") == "0"

    # Low-stock & Out-of-stock critical
    kpi.update_kpis(
        InventorySummary("2026-01-01", 18, 420, 12, 4, 2, 4, Decimal("3450.75"), Decimal("7990.50"), Decimal("4539.75")),
        pending_po_count=4,
    )
    tk_root.update_idletasks()
    assert kpi.card_low.value_lbl.cget("text") == "4"
    assert kpi.card_out.value_lbl.cget("text") == "2"
    assert "Immediate restock" in kpi.card_out.sub_lbl.cget("text")
    assert "4 pending PO" in kpi.card_suppliers.sub_lbl.cget("text")


# ----------------------------------------------------------------------
# 2.2 Pure-Tkinter Stock Health & Restock Urgency Canvas Charts
# ----------------------------------------------------------------------
def test_stock_charts_edge_states_and_configure_resizes(
    tk_root: tk.Tk,
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
    alert_engine: ThresholdAlertEngine,
) -> None:
    charts = StockChartsPanel(tk_root)
    charts.pack(fill="both", expand=True)
    tk_root.update_idletasks()

    # 1. Empty catalog (summary=None, products=[])
    charts.update_charts(None, [])  # type: ignore[arg-type]
    assert len(charts.health_canvas.find_all()) >= 1
    assert len(charts.urgency_canvas.find_all()) >= 1

    # 2. All-healthy catalog
    p_healthy = [ProductItem(1, "OK-1", "Healthy Item", qty_on_hand=40, reorder_point=10, target_stock=50)]
    s_healthy = InventorySummary("2026-01-01", 1, 40, 1, 0, 0, 1, Decimal("100.00"), Decimal("200.00"), Decimal("100.00"))
    charts.update_charts(s_healthy, p_healthy)
    assert len(charts.health_canvas.find_all()) > 2

    # 3. All-out-of-stock catalog (including reorder_point == 0 edge case)
    p_zero = [
        ProductItem(2, "OUT-0", "Zero Reorder", qty_on_hand=0, reorder_point=0, target_stock=10),
        ProductItem(3, "OUT-1", "Empty Item", qty_on_hand=0, reorder_point=12, target_stock=30),
    ]
    s_zero = InventorySummary("2026-01-01", 2, 0, 0, 0, 2, 1, Decimal("0.00"), Decimal("0.00"), Decimal("0.00"))
    charts.update_charts(s_zero, p_zero)
    assert len(charts.urgency_canvas.find_all()) > 2

    # 4. Mixed 18-SKU demo catalog -> verifies top-6 truncation & reorder markers
    seed_demo_store(inventory_db, inventory_engine, alert_engine)
    charts.update_charts(inventory_engine.compute_summary(), inventory_db.list_products())
    # Each of the 6 urgency bars draws: SKU label + track + bar + dashed marker + readout = 5 items => 30 items
    assert len(charts.urgency_canvas.find_all()) == 30

    # 5. <Configure> resize stress (tiny width=1 and wide width=900)
    for w, h in [(1, 1), (900, 220)]:
        charts.health_canvas.configure(width=w, height=h)
        charts.urgency_canvas.configure(width=w, height=h)
        tk_root.update_idletasks()
        charts.health_canvas.event_generate("<Configure>", width=w, height=h)
        charts.urgency_canvas.event_generate("<Configure>", width=w, height=h)
        tk_root.update_idletasks()
        assert len(charts.health_canvas.find_all()) > 0
        assert len(charts.urgency_canvas.find_all()) > 0


# ----------------------------------------------------------------------
# 2.3 5-Tab Retail Inventory & Alert Workspace
# ----------------------------------------------------------------------
def test_five_tab_workspace_interactions_filters_and_callbacks(
    tk_root: tk.Tk,
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
    alert_engine: ThresholdAlertEngine,
    po_engine: PurchaseOrderEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed_demo_store(inventory_db, inventory_engine, alert_engine)
    # Also add RETURN, DAMAGED, and ADJUSTMENT movements so all 5 MovementTypes are present
    inventory_engine.record_stock_movement("HW-HEX-SET", MovementType.RETURN, 2, "RET-99")
    inventory_engine.record_stock_movement("HW-HEX-SET", MovementType.DAMAGED, 1, "DMG-99")
    inventory_engine.record_stock_movement("HW-HEX-SET", MovementType.ADJUSTMENT, -1, "ADJ-99")

    # Suppress modal dialogs for invalid input validation checks
    warnings_shown: list[str] = []
    monkeypatch.setattr(messagebox, "showwarning", lambda t, m: warnings_shown.append(f"{t}:{m}"))
    monkeypatch.setattr(messagebox, "showerror", lambda t, m: warnings_shown.append(f"{t}:{m}"))

    callbacks: dict[str, list[object]] = {
        "mov": [],
        "prod": [],
        "ack": [],
        "ack_all": [],
        "po_csv": [],
        "po_txt": [],
        "sup_add": [],
        "sup_del": [],
    }

    tabs = InventoryTabsWorkspace(
        tk_root,
        currency_symbol="$",
        on_apply_movement=lambda *a: callbacks["mov"].append(a),
        on_add_product=lambda p: callbacks["prod"].append(p),
        on_ack_alert=lambda aid: callbacks["ack"].append(aid),
        on_ack_all_alerts=lambda: callbacks["ack_all"].append(True),
        on_export_po_csv=lambda d: callbacks["po_csv"].append(d),
        on_export_po_txt=lambda d: callbacks["po_txt"].append(d),
        on_add_supplier=lambda s: callbacks["sup_add"].append(s),
        on_delete_supplier=lambda sid: callbacks["sup_del"].append(sid),
    )
    tabs.pack(fill="both", expand=True)

    products = inventory_db.list_products()
    alerts = inventory_db.list_alert_events()
    drafts = po_engine.generate_restock_drafts(inventory_db)
    movements = inventory_db.list_movements()
    suppliers = inventory_db.list_suppliers()
    forecasts = alert_engine.compute_runout_forecasts()
    # Append an idle forecast (days_until_stockout=None) to verify None-rendering path
    forecasts.append(
        RunoutForecast(999, "IDLE-99", "Idle Forecast Item", 10, Decimal("0.00"), None, 5, False)
    )
    summary = inventory_engine.compute_summary()

    tabs.refresh_all_tabs(products, alerts, drafts, movements, suppliers, forecasts, summary)
    tk_root.update_idletasks()

    # Tab 1: Catalog filters + Quick-Adjust + Add Product
    assert len(tabs.catalog_tree.get_children()) == 18
    tabs.cat_status_var.set("Out of Stock")
    tabs._render_catalog_rows()
    assert len(tabs.catalog_tree.get_children()) == 2
    tabs.cat_status_var.set("Low Stock")
    tabs._render_catalog_rows()
    assert len(tabs.catalog_tree.get_children()) == 4
    tabs.cat_status_var.set("All")
    tabs.cat_search_var.set("Tamper")
    assert len(tabs.catalog_tree.get_children()) == 1
    tabs.cat_search_var.set("")

    # Quick-Adjust valid + invalid qty validation
    tabs.qa_sku_var.set("HW-HEX-SET")
    tabs.qa_type_var.set(MovementType.STOCK_OUT.value)
    tabs.qa_qty_var.set("bad_int")
    tabs._handle_apply_movement()
    assert len(warnings_shown) == 1

    tabs.qa_qty_var.set("3")
    tabs.qa_ref_var.set("POS-500")
    tabs._handle_apply_movement()
    assert callbacks["mov"][-1] == ("HW-HEX-SET", MovementType.STOCK_OUT, 3, "POS-500")

    # Add New Product form
    tabs._add_vars["add_sku"].set("NEW-SKU")
    tabs._add_vars["add_name"].set("New Grinder")
    tabs._add_vars["add_cat"].set("Coffee Gear")
    tabs._add_vars["add_qty"].set("10")
    tabs._add_vars["add_reorder"].set("5")
    tabs._add_vars["add_target"].set("20")
    tabs._add_vars["add_cost"].set("14.00")
    tabs._add_vars["add_price"].set("35.00")
    tabs._handle_add_product()
    assert len(callbacks["prod"]) == 1
    assert isinstance(callbacks["prod"][0], ProductItem)
    assert callbacks["prod"][0].sku == "NEW-SKU"

    # Tab 2: Active Alerts & Auto-Restock POs
    tabs.select_alerts_tab()
    assert len(tabs.alerts_tree.get_children()) == 6
    first_alert_iid = tabs.alerts_tree.get_children()[0]
    tabs.alerts_tree.selection_set(first_alert_iid)
    tabs._handle_ack_selected()
    assert callbacks["ack"] == [int(first_alert_iid)]

    assert len(tabs.po_tree.get_children()) == 4
    preview_text = tabs.po_preview.get("1.0", "end")
    assert "PURCHASE ORDER DRAFT" in preview_text
    tabs._handle_export_po_csv()
    tabs._handle_export_po_txt()
    assert len(callbacks["po_csv"]) == 1 and len(callbacks["po_txt"]) == 1

    # Tab 3: Movement Audit Log filtering across movement types
    tabs.mov_type_var.set(MovementType.DAMAGED.value)
    tabs._render_movement_rows()
    assert len(tabs.mov_tree.get_children()) == 1
    tabs.mov_type_var.set("ALL")
    tabs.mov_search_var.set("RET-99")
    assert len(tabs.mov_tree.get_children()) == 1
    tabs.mov_search_var.set("")

    # Tab 4: Suppliers Directory add & delete callbacks
    assert len(tabs.sup_tree.get_children()) == 4
    tabs._sup_vars["sup_name"].set("New Local Vendor")
    tabs._sup_vars["sup_contact"].set("Sam")
    tabs._sup_vars["sup_email"].set("sam@local.test")
    tabs._sup_vars["sup_phone"].set("555-9090")
    tabs._sup_vars["sup_lead"].set("6")
    tabs._handle_add_supplier()
    assert len(callbacks["sup_add"]) == 1

    first_sup_iid = tabs.sup_tree.get_children()[0]
    tabs.sup_tree.selection_set(first_sup_iid)
    tabs._handle_delete_supplier()
    assert callbacks["sup_del"] == [int(first_sup_iid)]

    # Tab 5: Valuation & Runout Forecast
    assert len(tabs.forecast_tree.get_children()) == 19
    assert "Category Wholesale Valuation" in str(tabs.cat_val_label.cget("text"))
