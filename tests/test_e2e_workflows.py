"""Full-stack End-to-End (E2E) GUI-to-SQLite workflow and Windows file-lock teardown tests."""

from __future__ import annotations

import csv
import json
import os
import tkinter as tk
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Iterator

import pytest

from src.gui import styles
from src.gui.app import InventoryStudioApp
from src.models.inventory_models import MovementType, StockStatus


@pytest.fixture(scope="module")
def tk_master() -> Iterator[tk.Tk]:
    """Single hidden Tk interpreter for the module to avoid Windows Tcl re-init races."""
    master = tk.Tk()
    master.withdraw()
    try:
        yield master
    finally:
        try:
            master.destroy()
        except tk.TclError:
            pass


@pytest.fixture
def isolated_app(
    tmp_path: Path, tk_master: tk.Tk
) -> Iterator[tuple[InventoryStudioApp, tk.Toplevel, Path, list[StockStatus]]]:
    """Boot full InventoryStudioApp against isolated tmp_path with silent mock audio."""
    db_path = tmp_path / "e2e_inventory.db"
    audio_calls: list[StockStatus] = []

    win = tk.Toplevel(tk_master)
    win.withdraw()
    app = InventoryStudioApp(win, db_path=db_path, start_monitor=True)  # type: ignore[arg-type]
    # Replace audio player with silent recorder so tests never emit audible beeps
    app.alert_engine._audio_player = lambda severity: audio_calls.append(severity)

    try:
        yield app, win, db_path, audio_calls
    finally:
        if app._monitor_after_id is not None or app.db._conn is not None:
            try:
                app.on_close()
            except tk.TclError:
                if app.db._conn is not None:
                    app.db.close()


# ----------------------------------------------------------------------
# 1. App Boot, Periodic Timer Cleanup & Windows SQLite Lock Release
# ----------------------------------------------------------------------
def test_app_boot_timer_cleanup_and_windows_sqlite_lock_release(
    tmp_path: Path, tk_master: tk.Tk
) -> None:
    db_path = tmp_path / "lock_release.db"
    win = tk.Toplevel(tk_master)
    win.withdraw()
    app = InventoryStudioApp(win, db_path=db_path, start_monitor=True)  # type: ignore[arg-type]
    app.alert_engine._audio_player = lambda _s: None
    win.update_idletasks()

    assert app.toolbar is not None
    assert app.kpi_strip is not None
    assert app.stock_charts is not None
    assert app.tabs is not None
    assert app._monitor_after_id is not None
    assert db_path.exists()

    # Invoke WM_DELETE_WINDOW close handler
    app.on_close()
    assert app._monitor_after_id is None

    # Confirm Windows SQLite WAL/SHM file handles are fully released
    os.remove(db_path)
    assert not db_path.exists()


# ----------------------------------------------------------------------
# 2. One-Click Seed Demo Store -> Alert Banner, Charts & PO Sync
# ----------------------------------------------------------------------
def test_e2e_seed_demo_store_updates_banner_kpis_charts_and_tabs(
    isolated_app: tuple[InventoryStudioApp, tk.Tk, Path, list[StockStatus]],
) -> None:
    app, root, _db_path, _audio = isolated_app

    app.on_seed_demo()
    root.update()

    # KPI Strip assertions
    assert app.kpi_strip.card_skus.value_lbl.cget("text") == "18 SKUs"
    assert app.kpi_strip.card_low.value_lbl.cget("text") == "4"
    assert app.kpi_strip.card_out.value_lbl.cget("text") == "2"
    assert app.kpi_strip.card_suppliers.value_lbl.cget("text") == "4"

    # Persistent Alert Banner visible in Rose-Crimson
    assert app._banner_visible is True
    assert app.alert_banner.cget("bg") == styles.ACCENT_CRIMSON
    assert "OUT OF STOCK" in app.banner_label.cget("text")

    # Charts & all 5 tabs populated
    assert len(app.stock_charts.health_canvas.find_all()) > 2
    assert len(app.stock_charts.urgency_canvas.find_all()) == 30
    assert len(app.tabs.catalog_tree.get_children()) == 18
    assert len(app.tabs.alerts_tree.get_children()) == 6
    assert len(app.tabs.po_tree.get_children()) == 4
    assert len(app.tabs.sup_tree.get_children()) == 4
    assert len(app.tabs.forecast_tree.get_children()) == 18
    assert len(app.tabs.mov_tree.get_children()) > 18


# ----------------------------------------------------------------------
# 3. Live STOCK_OUT Trigger -> Audio/Visual Alert -> Restock Recovery
# ----------------------------------------------------------------------
def test_e2e_live_stock_out_alert_mute_guard_and_restock_recovery(
    isolated_app: tuple[InventoryStudioApp, tk.Tk, Path, list[StockStatus]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, root, _db_path, audio_calls = isolated_app
    errors_shown: list[str] = []
    monkeypatch.setattr(messagebox, "showerror", lambda t, m: errors_shown.append(f"{t}: {m}"))

    app.on_seed_demo()
    root.update()
    assert len(audio_calls) == 0  # Seeding is silent

    # Drop HEALTHY SKU HW-HEX-SET (qty=37, reorder=12) to qty=9 via Tab 1 Quick-Adjust
    app.tabs.qa_sku_var.set("HW-HEX-SET")
    app.tabs.qa_type_var.set(MovementType.STOCK_OUT.value)
    app.tabs.qa_qty_var.set("28")
    app.tabs.qa_ref_var.set("POS-LIVE-1")
    app.tabs._handle_apply_movement()
    root.update()

    hex_item = app.db.get_product_by_sku("HW-HEX-SET")
    assert hex_item is not None and hex_item.qty_on_hand == 9
    assert hex_item.status == StockStatus.LOW_STOCK
    assert app.kpi_strip.card_low.value_lbl.cget("text") == "5"
    assert len(audio_calls) == 1  # Unmuted chime fired

    # Toggle Audio Muted ON and trigger another low-stock crossing -> must stay silent
    app.toolbar.chk_audio.invoke()
    assert app._audio_muted is True
    app.tabs.qa_sku_var.set("HW-TAPE-25")  # qty=31, reorder=10
    app.tabs.qa_type_var.set(MovementType.STOCK_OUT.value)
    app.tabs.qa_qty_var.set("23")
    app.tabs._handle_apply_movement()
    root.update()
    assert len(audio_calls) == 1  # Still 1; muted stayed silent

    # Excessive STOCK_OUT exceeding available qty (9) -> blocked cleanly without mutating
    app.tabs.qa_sku_var.set("HW-HEX-SET")
    app.tabs.qa_qty_var.set("99")
    app.tabs._handle_apply_movement()
    assert len(errors_shown) == 1
    assert app.db.get_product_by_sku("HW-HEX-SET").qty_on_hand == 9  # type: ignore[union-attr]

    # Restock HW-HEX-SET back to HEALTHY (+20 -> 29) and Acknowledge All in Tab 2
    app.tabs.qa_type_var.set(MovementType.STOCK_IN.value)
    app.tabs.qa_qty_var.set("20")
    app.tabs._handle_apply_movement()
    assert app.db.get_product_by_sku("HW-HEX-SET").status == StockStatus.HEALTHY  # type: ignore[union-attr]

    app.on_ack_all_alerts()
    root.update()
    assert app._banner_visible is False
    assert len(app.db.list_alert_events(unacknowledged_only=True)) == 0


# ----------------------------------------------------------------------
# 4. Bulk SKU CSV Import & Multi-Format Export Round-Trip
# ----------------------------------------------------------------------
def test_e2e_bulk_csv_import_and_all_five_export_roundtrips(
    isolated_app: tuple[InventoryStudioApp, tk.Tk, Path, list[StockStatus]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, root, _db_path, _audio = isolated_app
    monkeypatch.setattr(messagebox, "showinfo", lambda _t, _m: None)
    monkeypatch.setattr(messagebox, "showwarning", lambda _t, _m: None)

    app.on_seed_demo()
    root.update()
    assert len(app.tabs.catalog_tree.get_children()) == 18

    # 1. Bulk CSV Import (3 new SKUs)
    csv_in = tmp_path / "new_3_skus.csv"
    csv_in.write_text(
        "SKU,Name,Category,Qty,Reorder_Point,Target_Stock,Unit_Cost,Sell_Price,Supplier\n"
        "E2E-01,Ceramic Mug 12oz,Coffee Gear,25,8,40,$4.25,$12.00,RoastCraft Wholesale\n"
        "E2E-02,Insulated Wire Stripper,Electrical,4,10,25,$11.00,$24.50,VoltEdge Components\n"
        "E2E-03,Silicone Gasket Set,Hardware,18,6,30,$2.10,$6.99,Apex Hardware Distributors\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(filedialog, "askopenfilename", lambda **_kw: str(csv_in))
    app.on_import_csv()
    root.update()
    assert len(app.tabs.catalog_tree.get_children()) == 21

    # 2. Export all 5 formats to tmp_path and parse every file back
    val_file = tmp_path / "e2e_valuation.csv"
    mov_file = tmp_path / "e2e_movements.csv"
    snap_file = tmp_path / "e2e_snapshot.json"
    po_csv_file = tmp_path / "e2e_po.csv"
    po_txt_file = tmp_path / "e2e_po.txt"

    monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **_kw: str(val_file))
    app.on_export_valuation()

    monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **_kw: str(mov_file))
    app.on_export_movements()

    monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **_kw: str(snap_file))
    app.on_export_json()

    # Export selected PO in Tab 2 (first PO is auto-selected on refresh)
    monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **_kw: str(po_csv_file))
    app.tabs._handle_export_po_csv()

    monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **_kw: str(po_txt_file))
    app.tabs._handle_export_po_txt()

    # Parse and verify all 5 exported files
    with val_file.open("r", encoding="utf-8-sig") as fh:
        vrows = list(csv.DictReader(fh))
    assert len(vrows) == 21
    assert "Wholesale_Value" in vrows[0] and Decimal(vrows[0]["Unit_Cost"]) >= Decimal("0.00")

    with mov_file.open("r", encoding="utf-8-sig") as fh:
        mrows = list(csv.DictReader(fh))
    assert len(mrows) >= 21 and "Qty_Delta" in mrows[0]

    snap = json.loads(snap_file.read_text(encoding="utf-8"))
    assert snap["summary"]["total_skus"] == 21
    assert len(snap["products"]) == 21
    assert len(snap["purchase_order_drafts"]) == 4

    with po_csv_file.open("r", encoding="utf-8-sig") as fh:
        prows = list(csv.DictReader(fh))
    assert len(prows) > 0 and "Line_Total" in prows[0]

    po_txt = po_txt_file.read_text(encoding="utf-8")
    assert "PURCHASE ORDER DRAFT" in po_txt and "ESTIMATED WHOLESALE TOTAL" in po_txt
