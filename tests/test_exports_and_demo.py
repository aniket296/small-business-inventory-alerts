"""Unit tests for demo store seeder, bulk SKU CSV importer, and CSV/TXT/JSON exporters."""

from __future__ import annotations

import csv
import json
from pathlib import Path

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


def test_seed_demo_store_and_all_exports(
    tmp_path: Path,
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
    alert_engine: ThresholdAlertEngine,
    po_engine: PurchaseOrderEngine,
) -> None:
    stats = seed_demo_store(inventory_db, inventory_engine, alert_engine)
    assert stats["suppliers_count"] == 4
    assert stats["products_count"] == 18
    assert stats["active_alerts_count"] == 6
    assert stats["movements_count"] > 18

    summary = inventory_engine.compute_summary()
    assert summary.out_of_stock_count == 2
    assert summary.low_stock_count == 4
    assert summary.healthy_count == 12

    products = inventory_db.list_products()
    movements = inventory_db.list_movements()
    drafts = po_engine.generate_restock_drafts(inventory_db)
    assert len(drafts) == 4

    # Valuation CSV
    val_csv = tmp_path / "valuation.csv"
    assert export_valuation_csv(products, val_csv) == 18
    with val_csv.open("r", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 18
    assert "Wholesale_Value" in rows[0]

    # Movements CSV
    mov_csv = tmp_path / "movements.csv"
    assert export_movements_csv(movements, mov_csv) == len(movements)
    assert mov_csv.exists()

    # Purchase Order CSV & TXT
    po_csv = tmp_path / "po.csv"
    po_txt = tmp_path / "po.txt"
    assert export_purchase_order_csv(drafts[0], po_csv) == len(drafts[0].lines)
    export_purchase_order_txt(drafts[0], po_txt)
    assert drafts[0].supplier_name in po_txt.read_text(encoding="utf-8")

    # Full Inventory Snapshot JSON
    snap_json = tmp_path / "snapshot.json"
    export_inventory_json(summary, products, drafts, snap_json)
    payload = json.loads(snap_json.read_text(encoding="utf-8"))
    assert payload["summary"]["total_skus"] == 18
    assert len(payload["products"]) == 18
    assert len(payload["purchase_order_drafts"]) == 4


def test_bulk_sku_csv_importer(
    tmp_path: Path,
    inventory_db: InventoryDatabase,
    inventory_engine: InventoryEngine,
) -> None:
    csv_path = tmp_path / "bulk_skus.csv"
    csv_path.write_text(
        "SKU,Name,Category,Qty,Reorder_Point,Target_Stock,Unit_Cost,Sell_Price,Supplier\n"
        "imp-100,Ceramic Dripper,Coffee Gear,12,5,25,$9.50,$24.00,Artisan Supply\n"
        "IMP-101,Brass Nozzle,Hardware,3,10,30,\"$1,025.25\",\"$1,500.00\",Artisan Supply\n"
        "IMP-100,Duplicate SKU,General,5,2,10,1.00,2.00,Artisan Supply\n"
        ",Missing SKU Row,General,5,2,10,1.00,2.00,\n",
        encoding="utf-8",
    )

    result = import_products_csv(csv_path, inventory_db, inventory_engine)
    assert result["imported_count"] == 2
    assert result["skipped_rows"] == 2
    assert len(result["errors"]) == 2

    sup = inventory_db.get_supplier_by_name("Artisan Supply")
    assert sup is not None
    p1 = inventory_db.get_product_by_sku("IMP-100")
    p2 = inventory_db.get_product_by_sku("IMP-101")
    assert p1 is not None and p1.qty_on_hand == 12
    assert p2 is not None and str(p2.unit_cost) == "1025.25"
