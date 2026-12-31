"""High-volume stress benchmark: 500 SKUs, 15 suppliers, 3,000 movements, forecasts, POs, exports."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from src.core.inventory_db import InventoryDatabase
from src.core.inventory_engine import InventoryEngine
from src.core.purchase_order_engine import PurchaseOrderEngine
from src.core.report_exporter import (
    export_inventory_json,
    export_movements_csv,
    export_valuation_csv,
)
from src.core.threshold_alert_engine import ThresholdAlertEngine
from src.models.inventory_models import MovementType, ProductItem, Supplier


def test_500_skus_3000_movements_stress_pipeline(
    tmp_path: Path,
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
    alert_engine: ThresholdAlertEngine,
    po_engine: PurchaseOrderEngine,
) -> None:
    t0 = time.perf_counter()

    # 1. Seed 15 suppliers
    supplier_ids: list[int] = []
    for idx in range(15):
        s = inventory_engine.add_supplier(
            Supplier(
                None,
                f"Stress Supplier {idx:02d}",
                f"Rep {idx}",
                f"rep{idx}@supplier.test",
                f"555-01{idx:02d}",
                lead_time_days=3 + (idx % 8),
            )
        )
        assert s.supplier_id is not None
        supplier_ids.append(s.supplier_id)

    # 2. Seed 500 SKUs across 4 categories
    categories = ["Hardware", "Coffee Gear", "Consumables", "Electrical"]
    now_utc = datetime.now(timezone.utc)
    skus: list[str] = []
    for i in range(500):
        sku = f"STR-{i:04d}"
        skus.append(sku)
        cost = Decimal(f"{2 + (i % 40)}.{(i * 7) % 100:02d}")
        price = cost * Decimal("2") + Decimal("1.50")
        inventory_engine.add_product(
            ProductItem(
                None,
                sku,
                f"Stress Item {i:04d}",
                categories[i % 4],
                qty_on_hand=30,
                reorder_point=12,
                target_stock=45,
                unit_cost=cost,
                sell_price=price,
                supplier_id=supplier_ids[i % 15],
            ),
            created_at=(now_utc - timedelta(days=30)).strftime("%Y-%m-%dT09:00:00Z"),
        )

    # 3. Log 3,000 stock movements spanning 30 days (6 per SKU)
    for m_idx in range(3000):
        sku = skus[m_idx % 500]
        day_offset = 29 - (m_idx % 29)
        ts = (now_utc - timedelta(days=day_offset)).strftime("%Y-%m-%dT12:00:00Z")
        cycle = m_idx // 500
        if cycle == 0:
            inventory_engine.record_stock_movement(sku, MovementType.STOCK_IN, 10, f"IN-{m_idx}", created_at=ts)
        elif cycle in (1, 2):
            inventory_engine.record_stock_movement(sku, MovementType.STOCK_OUT, 12, f"OUT-{m_idx}", created_at=ts)
        elif cycle == 3:
            inventory_engine.record_stock_movement(sku, MovementType.DAMAGED, 2, f"DMG-{m_idx}", created_at=ts)
        elif cycle == 4:
            # Drop selected SKUs to LOW_STOCK or OUT_OF_STOCK
            delta = -14 if (m_idx % 5 == 0) else (-6 if (m_idx % 3 == 0) else 2)
            inventory_engine.record_stock_movement(sku, MovementType.ADJUSTMENT, delta, f"ADJ-{m_idx}", created_at=ts)
        else:
            inventory_engine.record_stock_movement(sku, MovementType.STOCK_IN, 1, f"TOP-{m_idx}", created_at=ts)

    # 4. Run full analytical & export pipeline
    summary = inventory_engine.compute_summary()
    eval_res = alert_engine.evaluate_thresholds(trigger_audio=False, muted=True)
    forecasts = alert_engine.compute_runout_forecasts(window_days=30)
    drafts = po_engine.generate_restock_drafts(inventory_db)

    products = inventory_db.list_products()
    movements = inventory_db.list_movements()
    export_valuation_csv(products, tmp_path / "stress_val.csv")
    export_movements_csv(movements, tmp_path / "stress_mov.csv")
    export_inventory_json(summary, products, drafts, tmp_path / "stress_snap.json")

    elapsed = time.perf_counter() - t0

    assert summary.total_skus == 500
    assert (
        summary.healthy_count + summary.low_stock_count + summary.out_of_stock_count
        == summary.total_skus
    )
    assert len(forecasts) == 500
    assert len(eval_res["active_alerts"]) > 0
    assert len(drafts) > 0
    for draft in drafts:
        expected_total = sum((line.line_total for line in draft.lines), Decimal("0.00"))
        assert draft.total_cost == expected_total

    assert elapsed < 4.0, f"Stress pipeline took {elapsed:.2f}s (expected < 4.0s)"
