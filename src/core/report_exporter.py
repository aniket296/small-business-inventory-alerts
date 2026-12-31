"""Bulk SKU CSV importer and forensic CSV/TXT/JSON exporters for inventory and POs."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from src.core.inventory_db import InventoryDatabase
from src.core.inventory_engine import InventoryEngine
from src.core.purchase_order_engine import PurchaseOrderEngine
from src.models.inventory_models import (
    InventorySummary,
    ProductItem,
    PurchaseOrderDraft,
    StockMovement,
    Supplier,
)
from src.utils.config import quantize_money


def _normalize_header(name: str) -> str:
    return name.strip().lower().replace(" ", "_").replace("-", "_")


def import_products_csv(
    csv_path: str | Path, db: InventoryDatabase, engine: InventoryEngine
) -> dict[str, Any]:
    """Import product SKUs from a CSV spreadsheet, auto-creating referenced suppliers.

    Expected columns (case-insensitive):
    SKU, Name, Category, Qty, Reorder_Point, Target_Stock, Unit_Cost, Sell_Price, Supplier
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    imported_count = 0
    skipped_rows = 0
    errors: list[str] = []

    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            return {"imported_count": 0, "skipped_rows": 0, "errors": ["CSV file has no header row."]}

        header_map = {_normalize_header(h): h for h in reader.fieldnames if h}

        def get_field(row: dict[str, Any], *aliases: str, default: str = "") -> str:
            for alias in aliases:
                orig = header_map.get(alias)
                if orig is not None and row.get(orig) is not None:
                    val = str(row[orig]).strip()
                    if val != "":
                        return val
            return default

        for row_num, row in enumerate(reader, start=2):
            try:
                sku = get_field(row, "sku", "product_sku", "code").upper()
                name = get_field(row, "name", "product_name", "product", "title")
                if not sku or not name:
                    raise ValueError("Missing required SKU or Name.")

                category = get_field(row, "category", "dept", default="General")
                qty = int(get_field(row, "qty", "qty_on_hand", "quantity", default="0"))
                reorder_pt = int(get_field(row, "reorder_point", "reorder_pt", "min_qty", default="10"))
                target_default = str(max(reorder_pt * 2, reorder_pt, 20))
                target_stock = int(
                    get_field(row, "target_stock", "target", "max_qty", default=target_default)
                )
                if target_stock < reorder_pt:
                    target_stock = reorder_pt

                unit_cost = quantize_money(get_field(row, "unit_cost", "cost", default="0.00"))
                sell_price = quantize_money(
                    get_field(row, "sell_price", "price", "retail_price", default="0.00")
                )
                supplier_name = get_field(row, "supplier", "supplier_name", "vendor")

                supplier_id = None
                if supplier_name:
                    existing_sup = db.get_supplier_by_name(supplier_name)
                    if existing_sup is None:
                        existing_sup = engine.add_supplier(
                            Supplier(supplier_id=None, name=supplier_name)
                        )
                    supplier_id = existing_sup.supplier_id

                engine.add_product(
                    ProductItem(
                        product_id=None,
                        sku=sku,
                        name=name,
                        category=category,
                        qty_on_hand=qty,
                        reorder_point=reorder_pt,
                        target_stock=target_stock,
                        unit_cost=unit_cost,
                        sell_price=sell_price,
                        supplier_id=supplier_id,
                    ),
                    initial_note=f"CSV Import ({path.name})",
                )
                imported_count += 1
            except Exception as exc:
                skipped_rows += 1
                errors.append(f"Row {row_num}: {exc}")

    return {
        "imported_count": imported_count,
        "skipped_rows": skipped_rows,
        "errors": errors,
    }


def export_valuation_csv(products: list[ProductItem], csv_path: str | Path) -> int:
    """Export active inventory valuation report as UTF-8-SIG CSV."""
    path = Path(csv_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = [
        "SKU",
        "Name",
        "Category",
        "Status",
        "Qty_On_Hand",
        "Reorder_Point",
        "Target_Stock",
        "Unit_Cost",
        "Sell_Price",
        "Wholesale_Value",
        "Retail_Value",
        "Margin_Pct",
        "Supplier",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for p in products:
            writer.writerow(
                [
                    p.sku,
                    p.name,
                    p.category,
                    p.status.value,
                    p.qty_on_hand,
                    p.reorder_point,
                    p.target_stock,
                    str(p.unit_cost),
                    str(p.sell_price),
                    str(p.wholesale_value),
                    str(p.retail_value),
                    str(p.unit_margin_pct),
                    p.supplier_name,
                ]
            )
    return len(products)


def export_movements_csv(movements: list[StockMovement], csv_path: str | Path) -> int:
    """Export immutable stock movement audit ledger as UTF-8-SIG CSV."""
    path = Path(csv_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = [
        "Movement_ID",
        "Timestamp",
        "SKU",
        "Product",
        "Type",
        "Qty_Delta",
        "Qty_After",
        "Unit_Cost",
        "Reference",
        "Notes",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for m in movements:
            writer.writerow(
                [
                    m.movement_id,
                    m.created_at,
                    m.sku,
                    m.product_name,
                    m.movement_type.value,
                    m.qty_delta,
                    m.qty_after,
                    str(m.unit_cost),
                    m.reference,
                    m.notes,
                ]
            )
    return len(movements)


def export_purchase_order_csv(draft: PurchaseOrderDraft, csv_path: str | Path) -> int:
    """Export a supplier PurchaseOrderDraft as UTF-8-SIG CSV."""
    path = Path(csv_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = [
        "Supplier",
        "Supplier_Email",
        "Lead_Time_Days",
        "SKU",
        "Product",
        "Qty_On_Hand",
        "Reorder_Point",
        "Target_Stock",
        "Order_Qty",
        "Unit_Cost",
        "Line_Total",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for line in draft.lines:
            writer.writerow(
                [
                    draft.supplier_name,
                    draft.supplier_email,
                    draft.lead_time_days,
                    line.sku,
                    line.product_name,
                    line.qty_on_hand,
                    line.reorder_point,
                    line.target_stock,
                    line.order_qty,
                    str(line.unit_cost),
                    str(line.line_total),
                ]
            )
    return len(draft.lines)


def export_purchase_order_txt(
    draft: PurchaseOrderDraft,
    txt_path: str | Path,
    currency_symbol: str = "$",
) -> None:
    """Export a formatted plain-text Purchase Order slip."""
    path = Path(txt_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    po_text = PurchaseOrderEngine().format_po_text(draft, currency_symbol=currency_symbol)
    path.write_text(po_text + "\n", encoding="utf-8")


def export_inventory_json(
    summary: InventorySummary,
    products: list[ProductItem],
    drafts: list[PurchaseOrderDraft],
    json_path: str | Path,
) -> None:
    """Export complete inventory valuation, SKU catalog, and PO drafts as structured JSON."""
    path = Path(json_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "summary": summary.to_dict(),
        "products": [p.to_dict() for p in products],
        "purchase_order_drafts": [d.to_dict() for d in drafts],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
