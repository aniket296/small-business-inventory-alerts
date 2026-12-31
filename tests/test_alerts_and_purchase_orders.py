"""Unit tests for threshold alerts, audio chime cooldown/mute, runout forecast, and POs."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from src.core.inventory_db import InventoryDatabase
from src.core.inventory_engine import InventoryEngine
from src.core.purchase_order_engine import PurchaseOrderEngine
from src.core.threshold_alert_engine import ThresholdAlertEngine
from src.models.inventory_models import (
    MovementType,
    ProductItem,
    StockStatus,
    Supplier,
)
from tests.conftest import MockClock


def test_threshold_transitions_deduplication_and_acknowledgement(
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
    alert_engine: ThresholdAlertEngine,
    audio_log: list[StockStatus],
) -> None:
    inventory_engine.add_product(
        ProductItem(
            None,
            "SKU-A",
            "Filter Pack",
            "Consumables",
            qty_on_hand=15,
            reorder_point=10,
            target_stock=30,
            unit_cost=Decimal("4.00"),
            sell_price=Decimal("10.00"),
        )
    )

    # Healthy -> no alerts, no chime
    res = alert_engine.evaluate_thresholds(trigger_audio=True, muted=False)
    assert len(res["new_alerts"]) == 0
    assert res["audio_played"] is False
    assert audio_log == []

    # Drop to LOW_STOCK (qty 8 <= reorder 10)
    inventory_engine.record_stock_movement("SKU-A", MovementType.STOCK_OUT, 7)
    res2 = alert_engine.evaluate_thresholds(trigger_audio=True, muted=False)
    assert len(res2["low_stock_items"]) == 1
    assert len(res2["new_alerts"]) == 1
    assert res2["new_alerts"][0].severity == StockStatus.LOW_STOCK
    assert res2["audio_played"] is True
    assert audio_log == [StockStatus.LOW_STOCK]

    # Re-evaluate immediately -> deduplicated, no second alert
    res3 = alert_engine.evaluate_thresholds(trigger_audio=True, muted=False)
    assert len(res3["new_alerts"]) == 0
    assert res3["audio_played"] is False

    # Acknowledge alert
    alert_id = res2["new_alerts"][0].alert_id
    assert alert_id is not None
    assert inventory_db.acknowledge_alert(alert_id) is True
    assert len(inventory_db.list_alert_events(unacknowledged_only=True)) == 0

    # Drop to OUT_OF_STOCK
    inventory_engine.record_stock_movement("SKU-A", MovementType.STOCK_OUT, 8)
    res4 = alert_engine.evaluate_thresholds(trigger_audio=False, muted=True)
    assert len(res4["out_of_stock_items"]) == 1
    assert len(res4["new_alerts"]) == 1
    assert res4["new_alerts"][0].severity == StockStatus.OUT_OF_STOCK


def test_audio_chime_cooldown_and_mute_override(
    alert_engine: ThresholdAlertEngine,
    audio_log: list[StockStatus],
    mock_clock: MockClock,
) -> None:
    assert alert_engine.play_audio_chime(StockStatus.LOW_STOCK, muted=True) is False
    assert audio_log == []

    assert alert_engine.play_audio_chime(StockStatus.LOW_STOCK, muted=False) is True
    assert audio_log == [StockStatus.LOW_STOCK]

    # Within 60s cooldown -> suppressed
    mock_clock.advance(30.0)
    assert alert_engine.play_audio_chime(StockStatus.OUT_OF_STOCK, muted=False) is False
    assert len(audio_log) == 1

    # Past 60s cooldown -> plays again
    mock_clock.advance(31.0)
    assert alert_engine.play_audio_chime(StockStatus.OUT_OF_STOCK, muted=False) is True
    assert audio_log == [StockStatus.LOW_STOCK, StockStatus.OUT_OF_STOCK]


def test_runout_forecast_velocity_and_lead_time_risk(
    inventory_engine: InventoryEngine,
    alert_engine: ThresholdAlertEngine,
) -> None:
    sup = inventory_engine.add_supplier(Supplier(None, "Slow Vendor", lead_time_days=8))
    inventory_engine.add_product(
        ProductItem(
            None,
            "FAST-01",
            "Fast Mover",
            "Consumables",
            qty_on_hand=35,
            reorder_point=10,
            target_stock=50,
            unit_cost=Decimal("2.00"),
            sell_price=Decimal("5.00"),
            supplier_id=sup.supplier_id,
        )
    )
    inventory_engine.add_product(
        ProductItem(
            None,
            "IDLE-01",
            "No Sales Item",
            "Hardware",
            qty_on_hand=10,
            reorder_point=5,
            target_stock=20,
        )
    )

    ref_date = date(2026, 7, 1)
    # 30 units out in trailing 30 days -> 1.00/day -> 5 units left -> 5.0 days <= 8 lead time -> at risk
    inventory_engine.record_stock_movement(
        "FAST-01",
        MovementType.STOCK_OUT,
        20,
        created_at=f"{(ref_date - timedelta(days=10)).isoformat()}T10:00:00Z",
    )
    inventory_engine.record_stock_movement(
        "FAST-01",
        MovementType.DAMAGED,
        10,
        created_at=f"{(ref_date - timedelta(days=3)).isoformat()}T10:00:00Z",
    )

    forecasts = {
        f.sku: f for f in alert_engine.compute_runout_forecasts(window_days=30, as_of=ref_date)
    }
    fast = forecasts["FAST-01"]
    assert fast.qty_on_hand == 5
    assert fast.avg_daily_outflow == Decimal("1.00")
    assert fast.days_until_stockout == Decimal("5.0")
    assert fast.supplier_lead_time_days == 8
    assert fast.lead_time_at_risk is True

    idle = forecasts["IDLE-01"]
    assert idle.avg_daily_outflow == Decimal("0.00")
    assert idle.days_until_stockout is None
    assert idle.lead_time_at_risk is False


def test_supplier_grouped_purchase_order_drafts(
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
    po_engine: PurchaseOrderEngine,
) -> None:
    s1 = inventory_engine.add_supplier(
        Supplier(None, "Vendor Alpha", "Alex", "alpha@test.io", "555-1111", 4)
    )
    inventory_engine.add_product(
        ProductItem(
            None,
            "A-1",
            "Item A1",
            "Hardware",
            qty_on_hand=2,
            reorder_point=5,
            target_stock=20,
            unit_cost=Decimal("10.00"),
            sell_price=Decimal("20.00"),
            supplier_id=s1.supplier_id,
        )
    )
    inventory_engine.add_product(
        ProductItem(
            None,
            "A-2",
            "Item A2",
            "Hardware",
            qty_on_hand=0,
            reorder_point=4,
            target_stock=12,
            unit_cost=Decimal("5.50"),
            sell_price=Decimal("12.00"),
            supplier_id=s1.supplier_id,
        )
    )
    # Unassigned low-stock SKU
    inventory_engine.add_product(
        ProductItem(
            None,
            "U-1",
            "Unassigned Low",
            "General",
            qty_on_hand=1,
            reorder_point=5,
            target_stock=10,
            unit_cost=Decimal("3.00"),
            sell_price=Decimal("7.00"),
            supplier_id=None,
        )
    )
    # Healthy SKU should be excluded
    inventory_engine.add_product(
        ProductItem(
            None,
            "H-1",
            "Healthy Item",
            "General",
            qty_on_hand=50,
            reorder_point=10,
            target_stock=50,
            unit_cost=Decimal("1.00"),
            sell_price=Decimal("2.00"),
            supplier_id=s1.supplier_id,
        )
    )

    drafts = po_engine.generate_restock_drafts(inventory_db)
    assert len(drafts) == 2

    alpha = drafts[0]
    assert alpha.supplier_name == "Vendor Alpha"
    assert len(alpha.lines) == 2
    assert alpha.total_units == (20 - 2) + (12 - 0)
    assert alpha.total_cost == Decimal("246.00")

    unassigned = drafts[1]
    assert unassigned.supplier_name == "Unassigned Supplier"
    assert unassigned.total_units == 9
    assert unassigned.total_cost == Decimal("27.00")

    slip = po_engine.format_po_text(alpha, currency_symbol="$")
    assert "Vendor Alpha" in slip
    assert "$246.00" in slip
