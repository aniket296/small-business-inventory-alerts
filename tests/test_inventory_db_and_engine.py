"""Unit tests for ACID SQLite persistence, atomic stock movements, and Decimal valuation."""

from __future__ import annotations

from decimal import Decimal

import pytest

from src.core.inventory_db import InventoryDatabase
from src.core.inventory_engine import InventoryEngine
from src.models.inventory_models import (
    MovementType,
    ProductItem,
    StockStatus,
    Supplier,
)


def test_supplier_crud_and_fk_on_delete_set_null(
    inventory_db: InventoryDatabase, inventory_engine: InventoryEngine
) -> None:
    sup = inventory_engine.add_supplier(
        Supplier(None, "Apex Wholesale", "Jane Doe", "jane@apex.test", "555-0100", 4)
    )
    assert sup.supplier_id is not None

    prod = inventory_engine.add_product(
        ProductItem(
            None,
            "  hw-bolt-10 ",
            "Stainless Bolt M10",
            "Hardware",
            qty_on_hand=20,
            reorder_point=8,
            target_stock=40,
            unit_cost=Decimal("0.45"),
            sell_price=Decimal("1.25"),
            supplier_id=sup.supplier_id,
        )
    )
    assert prod.sku == "HW-BOLT-10"
    assert prod.supplier_id == sup.supplier_id
    assert prod.supplier_name == "Apex Wholesale"

    assert inventory_db.delete_supplier(sup.supplier_id) is True
    refreshed = inventory_db.get_product_by_sku("HW-BOLT-10")
    assert refreshed is not None
    assert refreshed.supplier_id is None
    assert refreshed.supplier_name == ""


def test_atomic_movements_all_types_and_negative_stock_guard(
    inventory_db: InventoryDatabase, inventory_engine: InventoryEngine
) -> None:
    inventory_engine.add_product(
        ProductItem(
            None,
            "CG-TAMP",
            "Espresso Tamper",
            "Coffee Gear",
            qty_on_hand=10,
            reorder_point=5,
            target_stock=20,
            unit_cost=Decimal("15.00"),
            sell_price=Decimal("35.00"),
        )
    )

    # Opening stock logged automatically
    assert len(inventory_db.list_movements()) == 1

    # STOCK_IN
    p, m = inventory_engine.record_stock_movement("cg-tamp", MovementType.STOCK_IN, 5, "PO-1")
    assert p.qty_on_hand == 15 and m.qty_delta == 5 and m.qty_after == 15

    # STOCK_OUT
    p, m = inventory_engine.record_stock_movement("CG-TAMP", MovementType.STOCK_OUT, 8, "POS-1")
    assert p.qty_on_hand == 7 and m.qty_delta == -8 and m.qty_after == 7

    # DAMAGED
    p, m = inventory_engine.record_stock_movement("CG-TAMP", MovementType.DAMAGED, 2, "DMG-1")
    assert p.qty_on_hand == 5 and m.qty_delta == -2 and p.status == StockStatus.LOW_STOCK

    # RETURN
    p, m = inventory_engine.record_stock_movement("CG-TAMP", MovementType.RETURN, 1, "RET-1")
    assert p.qty_on_hand == 6 and m.qty_delta == 1 and p.status == StockStatus.HEALTHY

    # ADJUSTMENT (signed negative)
    p, m = inventory_engine.record_stock_movement("CG-TAMP", MovementType.ADJUSTMENT, -2, "CNT-1")
    assert p.qty_on_hand == 4 and m.qty_delta == -2

    # Negative-stock guard must reject and write zero rows
    mov_count_before = len(inventory_db.list_movements())
    with pytest.raises(ValueError, match="Negative stock blocked"):
        inventory_engine.record_stock_movement("CG-TAMP", MovementType.STOCK_OUT, 5)

    assert len(inventory_db.list_movements()) == mov_count_before
    still_four = inventory_db.get_product_by_sku("CG-TAMP")
    assert still_four is not None and still_four.qty_on_hand == 4


def test_decimal_valuation_precision_and_summary(
    inventory_engine: InventoryEngine,
) -> None:
    inventory_engine.add_product(
        ProductItem(
            None,
            "PREC-01",
            "Precision Part A",
            "Hardware",
            qty_on_hand=3,
            reorder_point=2,
            target_stock=10,
            unit_cost=Decimal("0.10"),
            sell_price=Decimal("0.30"),
        )
    )
    inventory_engine.add_product(
        ProductItem(
            None,
            "PREC-02",
            "Precision Part B",
            "Electrical",
            qty_on_hand=0,
            reorder_point=5,
            target_stock=15,
            unit_cost=Decimal("19.99"),
            sell_price=Decimal("39.99"),
        )
    )

    summary = inventory_engine.compute_summary()
    assert summary.total_skus == 2
    assert summary.total_units == 3
    assert summary.healthy_count == 1
    assert summary.out_of_stock_count == 1
    assert summary.low_stock_count == 0
    assert summary.total_wholesale_value == Decimal("0.30")
    assert summary.total_retail_value == Decimal("0.90")
    assert summary.potential_gross_margin == Decimal("0.60")
    assert summary.category_valuations["Hardware"] == Decimal("0.30")


def test_settings_persistence(inventory_db: InventoryDatabase) -> None:
    assert inventory_db.get_setting("audio_muted", "0") == "0"
    inventory_db.set_setting("audio_muted", "1")
    assert inventory_db.get_setting("audio_muted", "0") == "1"
