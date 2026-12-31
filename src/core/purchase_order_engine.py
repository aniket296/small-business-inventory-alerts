"""Supplier-grouped Auto-Restock Purchase Order generator and plain-text PO slip formatter."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Optional

from src.core.inventory_db import InventoryDatabase, utc_now_iso
from src.models.inventory_models import (
    ProductItem,
    PurchaseOrderDraft,
    PurchaseOrderLine,
    StockStatus,
    Supplier,
)
from src.utils.config import format_money, quantize_money


class PurchaseOrderEngine:
    """Groups LOW_STOCK and OUT_OF_STOCK SKUs by preferred supplier into restock PO drafts."""

    def generate_restock_drafts(
        self, db: InventoryDatabase
    ) -> list[PurchaseOrderDraft]:
        """Build sorted PurchaseOrderDraft objects for all active SKUs needing restock."""
        products = db.list_products(active_only=True)
        suppliers_by_id: dict[int, Supplier] = {
            s.supplier_id: s for s in db.list_suppliers() if s.supplier_id is not None
        }

        grouped: dict[Optional[int], list[ProductItem]] = defaultdict(list)
        for item in products:
            if item.status in (StockStatus.LOW_STOCK, StockStatus.OUT_OF_STOCK):
                grouped[item.supplier_id].append(item)

        generated_at = utc_now_iso()
        drafts: list[PurchaseOrderDraft] = []

        for supplier_id, items in grouped.items():
            supplier = (
                suppliers_by_id.get(supplier_id) if supplier_id is not None else None
            )
            supplier_name = supplier.name if supplier else "Unassigned Supplier"
            supplier_email = supplier.email if supplier else ""
            supplier_phone = supplier.phone if supplier else ""
            lead_time = supplier.lead_time_days if supplier else 5

            lines: list[PurchaseOrderLine] = []
            for item in sorted(items, key=lambda p: (p.qty_on_hand, p.sku)):
                if item.product_id is None:
                    continue
                order_qty = max(
                    item.target_stock - item.qty_on_hand,
                    max(item.reorder_point, 1),
                )
                line_total = quantize_money(Decimal(order_qty) * item.unit_cost)
                lines.append(
                    PurchaseOrderLine(
                        product_id=item.product_id,
                        sku=item.sku,
                        product_name=item.name,
                        qty_on_hand=item.qty_on_hand,
                        reorder_point=item.reorder_point,
                        target_stock=item.target_stock,
                        order_qty=order_qty,
                        unit_cost=item.unit_cost,
                        line_total=line_total,
                    )
                )

            drafts.append(
                PurchaseOrderDraft(
                    supplier_id=supplier_id,
                    supplier_name=supplier_name,
                    supplier_email=supplier_email,
                    supplier_phone=supplier_phone,
                    lead_time_days=lead_time,
                    generated_at=generated_at,
                    lines=lines,
                )
            )

        drafts.sort(
            key=lambda d: (
                d.supplier_id is None,
                -d.total_cost,
                d.supplier_name.lower(),
            )
        )
        return drafts

    def format_po_text(
        self, draft: PurchaseOrderDraft, currency_symbol: str = "$"
    ) -> str:
        """Render a clean, email-ready plain-text Purchase Order slip."""
        sep = "=" * 78
        thin = "-" * 78
        lines_out = [
            sep,
            "PURCHASE ORDER DRAFT (AUTO-RESTOCK)",
            sep,
            f"Generated At : {draft.generated_at}",
            f"Supplier     : {draft.supplier_name}",
            f"Email        : {draft.supplier_email or 'N/A'}",
            f"Phone        : {draft.supplier_phone or 'N/A'}",
            f"Lead Time    : {draft.lead_time_days} day(s)",
            thin,
            f"{'SKU':<14} {'Product':<26} {'OnHand':>6} {'Order':>6} {'UnitCost':>10} {'LineTotal':>11}",
            thin,
        ]

        for line in draft.lines:
            name_trunc = (
                line.product_name[:24] + ".."
                if len(line.product_name) > 26
                else line.product_name
            )
            unit_str = format_money(line.unit_cost, currency_symbol)
            total_str = format_money(line.line_total, currency_symbol)
            lines_out.append(
                f"{line.sku:<14} {name_trunc:<26} {line.qty_on_hand:>6} "
                f"{line.order_qty:>6} {unit_str:>10} {total_str:>11}"
            )

        lines_out.extend(
            [
                thin,
                f"{'TOTAL UNITS:':<54} {draft.total_units:>6}",
                f"{'ESTIMATED WHOLESALE TOTAL:':<64} {format_money(draft.total_cost, currency_symbol):>13}",
                sep,
            ]
        )
        return "\n".join(lines_out)
