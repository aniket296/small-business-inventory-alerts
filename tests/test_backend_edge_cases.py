"""Deep-coverage backend edge-case tests for SQLite vault, movements, alerts, POs, and exports."""

from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

import src.core.threshold_alert_engine as alert_mod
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
from src.core.threshold_alert_engine import (
    ThresholdAlertEngine,
    default_windows_audio_player,
)
from src.models.inventory_models import (
    MovementType,
    ProductItem,
    StockStatus,
    Supplier,
)
from tests.conftest import MockClock


# ----------------------------------------------------------------------
# 1.1 ACID SQLite Vault, Atomic Movements & Negative-Stock Guard
# ----------------------------------------------------------------------
def test_strict_negative_stock_guard_and_zero_bogus_rows(
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
) -> None:
    inventory_engine.add_product(
        ProductItem(
            None,
            "GUARD-01",
            "Brass Fitting",
            "Hardware",
            qty_on_hand=5,
            reorder_point=2,
            target_stock=15,
            unit_cost=Decimal("2.50"),
            sell_price=Decimal("6.00"),
        )
    )
    initial_movements = len(inventory_db.list_movements())
    assert initial_movements == 1

    for mtype, qty in [
        (MovementType.STOCK_OUT, 6),
        (MovementType.DAMAGED, 6),
        (MovementType.ADJUSTMENT, -6),
    ]:
        with pytest.raises(ValueError, match="5"):
            inventory_engine.record_stock_movement("GUARD-01", mtype, qty)

    refreshed = inventory_db.get_product_by_sku("GUARD-01")
    assert refreshed is not None
    assert refreshed.qty_on_hand == 5
    assert len(inventory_db.list_movements()) == initial_movements


def test_invalid_inputs_rejected_cleanly(
    inventory_engine: InventoryEngine,
) -> None:
    inventory_engine.add_product(
        ProductItem(
            None,
            "sku-001",
            "Valid Product",
            "General",
            qty_on_hand=10,
            reorder_point=5,
            target_stock=20,
            unit_cost=Decimal("5.00"),
            sell_price=Decimal("10.00"),
        )
    )

    # Duplicate SKU (case-insensitive)
    with pytest.raises(ValueError, match="already exists"):
        inventory_engine.add_product(
            ProductItem(None, "SKU-001", "Duplicate", qty_on_hand=1, reorder_point=1, target_stock=5)
        )

    # Negative cost / sell price
    with pytest.raises(ValueError, match="Unit cost"):
        inventory_engine.add_product(
            ProductItem(None, "NEG-C", "Bad Cost", unit_cost=Decimal("-1.00"))
        )
    with pytest.raises(ValueError, match="Sell price"):
        inventory_engine.add_product(
            ProductItem(None, "NEG-P", "Bad Price", sell_price=Decimal("-0.01"))
        )

    # target_stock < reorder_point
    with pytest.raises(ValueError, match="Target stock"):
        inventory_engine.add_product(
            ProductItem(None, "BAD-TGT", "Bad Target", reorder_point=15, target_stock=10)
        )

    # Zero/negative quantities on STOCK_IN, STOCK_OUT, RETURN, DAMAGED; zero on ADJUSTMENT
    for mtype in (
        MovementType.STOCK_IN,
        MovementType.STOCK_OUT,
        MovementType.RETURN,
        MovementType.DAMAGED,
    ):
        with pytest.raises(ValueError):
            inventory_engine.record_stock_movement("SKU-001", mtype, 0)
        with pytest.raises(ValueError):
            inventory_engine.record_stock_movement("SKU-001", mtype, -3)

    with pytest.raises(ValueError, match="non-zero"):
        inventory_engine.record_stock_movement("SKU-001", MovementType.ADJUSTMENT, 0)


def test_exact_decimal_valuation_across_300_cycles_and_zero_sell_price(
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
) -> None:
    inventory_engine.add_product(
        ProductItem(
            None,
            "DEC-01",
            "Precision Widget",
            "Hardware",
            qty_on_hand=100,
            reorder_point=10,
            target_stock=120,
            unit_cost=Decimal("12.35"),
            sell_price=Decimal("19.99"),
        )
    )
    zero_price = inventory_engine.add_product(
        ProductItem(
            None,
            "FREE-01",
            "Promo Sample",
            "Consumables",
            qty_on_hand=5,
            reorder_point=2,
            target_stock=10,
            unit_cost=Decimal("0.00"),
            sell_price=Decimal("0.00"),
        )
    )
    assert zero_price.unit_margin_pct == Decimal("0.00")

    # 300 movement cycles: 150 STOCK_IN (+3) and 150 STOCK_OUT (-2) => net +150 => 250 units
    for i in range(150):
        inventory_engine.record_stock_movement("DEC-01", MovementType.STOCK_IN, 3, f"IN-{i}")
        inventory_engine.record_stock_movement("DEC-01", MovementType.STOCK_OUT, 2, f"OUT-{i}")

    p = inventory_db.get_product_by_sku("DEC-01")
    assert p is not None
    assert p.qty_on_hand == 250
    assert p.wholesale_value == Decimal("3087.50")
    assert p.retail_value == Decimal("4997.50")
    assert p.unit_margin_pct == Decimal("38.22")

    summary = inventory_engine.compute_summary()
    assert summary.total_wholesale_value == Decimal("3087.50")
    assert summary.total_retail_value == Decimal("4997.50")
    assert summary.potential_gross_margin == Decimal("1910.00")


def test_foreign_key_set_null_and_cascade_deletes(
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
    alert_engine: ThresholdAlertEngine,
) -> None:
    sup = inventory_engine.add_supplier(Supplier(None, "Cascade Vendor", lead_time_days=4))
    prod = inventory_engine.add_product(
        ProductItem(
            None,
            "FK-01",
            "Linked Item",
            "Hardware",
            qty_on_hand=3,
            reorder_point=10,
            target_stock=20,
            supplier_id=sup.supplier_id,
        )
    )
    assert prod.product_id is not None and sup.supplier_id is not None
    alert_engine.evaluate_thresholds(trigger_audio=False, muted=True)
    assert len(inventory_db.list_movements(product_id=prod.product_id)) == 1
    assert len(inventory_db.list_alert_events()) == 1

    # Delete supplier -> product survives with supplier_id=None
    assert inventory_db.delete_supplier(sup.supplier_id) is True
    p_after_sup = inventory_db.get_product(prod.product_id)
    assert p_after_sup is not None and p_after_sup.supplier_id is None

    # Delete product -> child stock_movements and alert_events cascade-delete
    assert inventory_db.delete_product(prod.product_id) is True
    assert inventory_db.list_movements(product_id=prod.product_id) == []
    assert inventory_db.list_alert_events() == []


# ----------------------------------------------------------------------
# 1.2 Threshold Monitor, Audio Cooldown/Mute, Runout Forecast & POs
# ----------------------------------------------------------------------
def test_alert_transitions_deduplication_escalation_and_recovery(
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
    alert_engine: ThresholdAlertEngine,
) -> None:
    inventory_engine.add_product(
        ProductItem(None, "TR-01", "Espresso Seal", "Coffee Gear", 15, 10, 30)
    )

    # HEALTHY (15) -> LOW_STOCK (8)
    inventory_engine.record_stock_movement("TR-01", MovementType.STOCK_OUT, 7)
    r1 = alert_engine.evaluate_thresholds(trigger_audio=False, muted=True)
    assert len(r1["new_alerts"]) == 1
    assert r1["new_alerts"][0].severity == StockStatus.LOW_STOCK

    # Still LOW_STOCK (6) -> no duplicate alert
    inventory_engine.record_stock_movement("TR-01", MovementType.STOCK_OUT, 2)
    r2 = alert_engine.evaluate_thresholds(trigger_audio=False, muted=True)
    assert len(r2["new_alerts"]) == 0

    # Escalate to OUT_OF_STOCK (0) -> creates critical alert
    inventory_engine.record_stock_movement("TR-01", MovementType.STOCK_OUT, 6)
    r3 = alert_engine.evaluate_thresholds(trigger_audio=False, muted=True)
    assert len(r3["new_alerts"]) == 1
    assert r3["new_alerts"][0].severity == StockStatus.OUT_OF_STOCK

    # Acknowledge all, restock to HEALTHY (20), then drop back to LOW_STOCK (5) -> fresh alert
    inventory_db.acknowledge_all_alerts()
    inventory_engine.record_stock_movement("TR-01", MovementType.STOCK_IN, 20)
    r4 = alert_engine.evaluate_thresholds(trigger_audio=False, muted=True)
    assert len(r4["new_alerts"]) == 0

    inventory_engine.record_stock_movement("TR-01", MovementType.STOCK_OUT, 15)
    r5 = alert_engine.evaluate_thresholds(trigger_audio=False, muted=True)
    assert len(r5["new_alerts"]) == 1
    assert r5["new_alerts"][0].severity == StockStatus.LOW_STOCK


def test_audio_cooldown_mute_and_winsound_failure_fallback(
    inventory_engine: InventoryEngine,
    alert_engine: ThresholdAlertEngine,
    audio_log: list[StockStatus],
    mock_clock: MockClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inventory_engine.add_product(
        ProductItem(None, "AUD-01", "Low Item", "General", 2, 10, 20)
    )

    # First evaluation plays chime; second within cooldown is throttled
    r1 = alert_engine.evaluate_thresholds(trigger_audio=True, muted=False)
    r2 = alert_engine.evaluate_thresholds(trigger_audio=True, muted=False)
    assert r1["audio_played"] is True
    assert r2["audio_played"] is False
    assert audio_log == [StockStatus.LOW_STOCK]

    # Advance past cooldown with muted=True -> never plays
    mock_clock.advance(120.0)
    assert alert_engine.play_audio_chime(StockStatus.OUT_OF_STOCK, muted=True) is False
    assert len(audio_log) == 1

    # Default winsound fallback must never raise even if winsound.Beep fails or is None
    class FailingWinsound:
        @staticmethod
        def Beep(_freq: int, _dur: int) -> None:
            raise RuntimeError("No audio device")

    monkeypatch.setattr(alert_mod, "winsound", FailingWinsound)
    default_windows_audio_player(StockStatus.OUT_OF_STOCK)
    default_windows_audio_player(StockStatus.LOW_STOCK)

    monkeypatch.setattr(alert_mod, "winsound", None)
    default_windows_audio_player(StockStatus.OUT_OF_STOCK)


def test_runout_forecast_at_risk_zero_outflow_and_zero_stock(
    inventory_engine: InventoryEngine,
    alert_engine: ThresholdAlertEngine,
) -> None:
    sup = inventory_engine.add_supplier(Supplier(None, "7-Day Vendor", lead_time_days=7))
    ref_day = date(2026, 8, 15)

    # SKU 1: 110 opening - 90 out over 30d => 20 left, 3.00/day => 6.7 days <= 7 => at risk
    inventory_engine.add_product(
        ProductItem(None, "RUN-RISK", "Fast SKU", "Consumables", 110, 25, 100, supplier_id=sup.supplier_id),
        created_at=f"{(ref_day - timedelta(days=29)).isoformat()}T08:00:00Z",
    )
    inventory_engine.record_stock_movement(
        "RUN-RISK", MovementType.STOCK_OUT, 90,
        created_at=f"{(ref_day - timedelta(days=5)).isoformat()}T12:00:00Z",
    )

    # SKU 2: zero recent outflow -> None, not at risk
    inventory_engine.add_product(
        ProductItem(None, "RUN-IDLE", "Idle SKU", "Hardware", 12, 5, 20, supplier_id=sup.supplier_id)
    )

    # SKU 3: 0 on hand with positive outflow -> 0.0 days, at risk
    inventory_engine.add_product(
        ProductItem(None, "RUN-ZERO", "Empty SKU", "Electrical", 15, 5, 20, supplier_id=sup.supplier_id),
        created_at=f"{(ref_day - timedelta(days=20)).isoformat()}T08:00:00Z",
    )
    inventory_engine.record_stock_movement(
        "RUN-ZERO", MovementType.STOCK_OUT, 15,
        created_at=f"{(ref_day - timedelta(days=2)).isoformat()}T12:00:00Z",
    )

    fmap = {
        f.sku: f
        for f in alert_engine.compute_runout_forecasts(window_days=30, as_of=ref_day)
    }
    assert fmap["RUN-RISK"].avg_daily_outflow == Decimal("3.00")
    assert fmap["RUN-RISK"].days_until_stockout == Decimal("6.7")
    assert fmap["RUN-RISK"].lead_time_at_risk is True

    assert fmap["RUN-IDLE"].days_until_stockout is None
    assert fmap["RUN-IDLE"].lead_time_at_risk is False

    assert fmap["RUN-ZERO"].days_until_stockout == Decimal("0.0")
    assert fmap["RUN-ZERO"].lead_time_at_risk is True


def test_po_grouping_multiple_suppliers_unassigned_and_healthy_excluded(
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
    po_engine: PurchaseOrderEngine,
) -> None:
    s1 = inventory_engine.add_supplier(Supplier(None, "Alpha Supply", email="a@alpha.test", lead_time_days=3))
    s2 = inventory_engine.add_supplier(Supplier(None, "Beta Supply", email="b@beta.test", lead_time_days=6))

    inventory_engine.add_product(
        ProductItem(None, "P1", "Alpha Low", "Hardware", 3, 10, 30, Decimal("4.50"), Decimal("10.00"), s1.supplier_id)
    )
    inventory_engine.add_product(
        ProductItem(None, "P2", "Beta Out", "Electrical", 0, 8, 25, Decimal("11.20"), Decimal("24.00"), s2.supplier_id)
    )
    inventory_engine.add_product(
        ProductItem(None, "P3", "Unassigned Low", "General", 2, 5, 15, Decimal("3.00"), Decimal("8.00"), None)
    )
    inventory_engine.add_product(
        ProductItem(None, "P4", "Healthy Excluded", "General", 40, 10, 40, Decimal("5.00"), Decimal("12.00"), s1.supplier_id)
    )

    drafts = po_engine.generate_restock_drafts(inventory_db)
    names = [d.supplier_name for d in drafts]
    assert len(drafts) == 3
    assert "Alpha Supply" in names and "Beta Supply" in names and "Unassigned Supplier" in names

    by_name = {d.supplier_name: d for d in drafts}
    assert by_name["Alpha Supply"].total_units == 27
    assert by_name["Alpha Supply"].total_cost == Decimal("121.50")
    assert by_name["Beta Supply"].total_units == 25
    assert by_name["Beta Supply"].total_cost == Decimal("280.00")
    assert by_name["Unassigned Supplier"].total_units == 13
    assert by_name["Unassigned Supplier"].total_cost == Decimal("39.00")

    for draft in drafts:
        slip = po_engine.format_po_text(draft)
        assert draft.supplier_name in slip
        assert len(slip) > 100


# ----------------------------------------------------------------------
# 1.3 Messy Bulk SKU CSV Importer & Export Round-Trip
# ----------------------------------------------------------------------
def test_messy_bulk_csv_importer_and_full_export_roundtrip(
    tmp_path: Path,
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
    alert_engine: ThresholdAlertEngine,
    po_engine: PurchaseOrderEngine,
) -> None:
    messy_csv = tmp_path / "messy_skus.csv"
    messy_csv.write_text(
        "SKU,Name,Category,Qty,Reorder_Point,Target_Stock,Unit_Cost,Sell_Price,Supplier\n"
        "MSY-01,Espresso Valve,Coffee Gear,12,5,25,$14.50,$32.00,Messy Vendor A\n"
        "MSY-02,Commercial Grinder,Coffee Gear,2,4,10,\"$1,200.00\",\"$1,850.00\",Messy Vendor B\n"
        "MSY-01,Duplicate Row,Coffee Gear,5,2,10,$5.00,$10.00,Messy Vendor A\n"
        "MSY-NEG,Negative Price,Hardware,5,2,10,$4.00,-$12.00,Messy Vendor A\n"
        ",,,,,,,,\n",
        encoding="utf-8",
    )

    res = import_products_csv(messy_csv, inventory_db, inventory_engine)
    assert res["imported_count"] == 2
    assert res["skipped_rows"] == 3
    assert len(res["errors"]) == 3
    assert inventory_db.get_supplier_by_name("Messy Vendor A") is not None
    assert inventory_db.get_supplier_by_name("Messy Vendor B") is not None

    # Full demo store export round-trip
    seed_demo_store(inventory_db, inventory_engine, alert_engine)
    products = inventory_db.list_products()
    movements = inventory_db.list_movements()
    drafts = po_engine.generate_restock_drafts(inventory_db)
    summary = inventory_engine.compute_summary()

    val_p = tmp_path / "val.csv"
    mov_p = tmp_path / "mov.csv"
    po_csv_p = tmp_path / "po.csv"
    po_txt_p = tmp_path / "po.txt"
    snap_p = tmp_path / "snap.json"

    assert export_valuation_csv(products, val_p) == 18
    assert export_movements_csv(movements, mov_p) == len(movements)
    assert export_purchase_order_csv(drafts[0], po_csv_p) == len(drafts[0].lines)
    export_purchase_order_txt(drafts[0], po_txt_p)
    export_inventory_json(summary, products, drafts, snap_p)

    with val_p.open("r", encoding="utf-8-sig") as fh:
        vrows = list(csv.DictReader(fh))
    assert len(vrows) == 18
    assert Decimal(vrows[0]["Wholesale_Value"]) == (
        Decimal(vrows[0]["Qty_On_Hand"]) * Decimal(vrows[0]["Unit_Cost"])
    )

    with mov_p.open("r", encoding="utf-8-sig") as fh:
        mrows = list(csv.DictReader(fh))
    assert len(mrows) == len(movements)

    with po_csv_p.open("r", encoding="utf-8-sig") as fh:
        prows = list(csv.DictReader(fh))
    assert len(prows) == len(drafts[0].lines) and len(prows) > 0

    assert drafts[0].supplier_name in po_txt_p.read_text(encoding="utf-8")

    snap = json.loads(snap_p.read_text(encoding="utf-8"))
    assert snap["summary"]["total_skus"] == 18
    assert len(snap["purchase_order_drafts"]) == 4
