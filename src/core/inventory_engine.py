"""Atomic stock movement engine and exact Decimal inventory valuation aggregator."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Optional

from src.core.inventory_db import InventoryDatabase, utc_now_iso
from src.models.inventory_models import (
    InventorySummary,
    MovementType,
    ProductItem,
    StockMovement,
    StockStatus,
    Supplier,
)
from src.utils.config import quantize_money


class InventoryEngine:
    """Business-rule validation and atomic movement orchestration over InventoryDatabase."""

    def __init__(self, db: InventoryDatabase) -> None:
        self.db = db

    def add_supplier(self, supplier: Supplier) -> Supplier:
        """Validate and persist a new supplier."""
        if not supplier.name or not supplier.name.strip():
            raise ValueError("Supplier name cannot be empty.")
        if supplier.lead_time_days < 0:
            raise ValueError("Supplier lead time days must be >= 0.")
        existing = self.db.get_supplier_by_name(supplier.name)
        if existing is not None:
            raise ValueError(f"Supplier '{supplier.name}' already exists.")
        return self.db.create_supplier(supplier)

    def add_product(
        self,
        product: ProductItem,
        initial_note: str = "Opening Stock",
        created_at: Optional[str] = None,
    ) -> ProductItem:
        """Validate and persist a new product SKU, recording opening STOCK_IN if qty > 0."""
        if not product.sku or not product.sku.strip():
            raise ValueError("Product SKU cannot be empty.")
        if not product.name or not product.name.strip():
            raise ValueError("Product name cannot be empty.")
        if product.qty_on_hand < 0:
            raise ValueError("Initial quantity on hand must be >= 0.")
        if product.reorder_point < 0:
            raise ValueError("Reorder point must be >= 0.")
        if product.target_stock < product.reorder_point:
            raise ValueError(
                f"Target stock ({product.target_stock}) must be >= reorder point ({product.reorder_point})."
            )
        if product.unit_cost < Decimal("0.00"):
            raise ValueError("Unit cost must be >= 0.00.")
        if product.sell_price < Decimal("0.00"):
            raise ValueError("Sell price must be >= 0.00.")
        if self.db.get_product_by_sku(product.sku) is not None:
            raise ValueError(f"Product SKU '{product.sku}' already exists.")

        opening_qty = product.qty_on_hand
        initial_record = ProductItem(
            product_id=None,
            sku=product.sku,
            name=product.name,
            category=product.category,
            qty_on_hand=0,
            reorder_point=product.reorder_point,
            target_stock=product.target_stock,
            unit_cost=product.unit_cost,
            sell_price=product.sell_price,
            supplier_id=product.supplier_id,
            supplier_name=product.supplier_name,
            active=product.active,
            updated_at=created_at or utc_now_iso(),
        )
        created = self.db.create_product(initial_record)
        assert created.product_id is not None

        if opening_qty > 0:
            updated_product, _ = self.db.record_movement_atomic(
                product_id=created.product_id,
                movement_type=MovementType.STOCK_IN,
                qty_delta=opening_qty,
                reference="OPENING",
                notes=initial_note,
                created_at=created_at,
            )
            return updated_product

        return created

    def record_stock_movement(
        self,
        sku: str,
        movement_type: MovementType,
        quantity: int,
        reference: str = "",
        notes: str = "",
        created_at: Optional[str] = None,
    ) -> tuple[ProductItem, StockMovement]:
        """Validate movement rules, guard against negative stock, and execute atomically."""
        product = self.db.get_product_by_sku(sku)
        if product is None or product.product_id is None:
            raise ValueError(f"Product SKU '{sku.strip().upper()}' not found.")

        qty_int = int(quantity)
        if movement_type in (MovementType.STOCK_IN, MovementType.RETURN):
            if qty_int <= 0:
                raise ValueError(f"{movement_type.value} requires a positive quantity (> 0).")
            qty_delta = qty_int
        elif movement_type in (MovementType.STOCK_OUT, MovementType.DAMAGED):
            if qty_int <= 0:
                raise ValueError(f"{movement_type.value} requires a positive quantity (> 0).")
            qty_delta = -qty_int
        elif movement_type == MovementType.ADJUSTMENT:
            if qty_int == 0:
                raise ValueError("ADJUSTMENT requires a non-zero signed quantity delta.")
            qty_delta = qty_int
        else:
            raise ValueError(f"Unsupported movement type: {movement_type}")

        if product.qty_on_hand + qty_delta < 0:
            raise ValueError(
                f"Negative stock blocked for SKU '{product.sku}': "
                f"only {product.qty_on_hand} unit(s) available, cannot apply delta {qty_delta}."
            )

        return self.db.record_movement_atomic(
            product_id=product.product_id,
            movement_type=movement_type,
            qty_delta=qty_delta,
            reference=reference,
            notes=notes,
            created_at=created_at,
        )

    def compute_summary(self) -> InventorySummary:
        """Aggregate active SKUs, status counts, exact Decimal valuations, and category totals."""
        products = self.db.list_products(active_only=True)
        suppliers = self.db.list_suppliers()

        total_units = 0
        healthy_count = 0
        low_stock_count = 0
        out_of_stock_count = 0
        total_wholesale = Decimal("0.00")
        total_retail = Decimal("0.00")
        category_totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))

        for item in products:
            total_units += item.qty_on_hand
            status = item.status
            if status == StockStatus.HEALTHY:
                healthy_count += 1
            elif status == StockStatus.LOW_STOCK:
                low_stock_count += 1
            else:
                out_of_stock_count += 1

            w_val = item.wholesale_value
            r_val = item.retail_value
            total_wholesale += w_val
            total_retail += r_val
            category_totals[item.category] += w_val

        total_wholesale = quantize_money(total_wholesale)
        total_retail = quantize_money(total_retail)
        gross_margin = quantize_money(total_retail - total_wholesale)

        sorted_categories = {
            cat: quantize_money(val)
            for cat, val in sorted(
                category_totals.items(), key=lambda kv: kv[1], reverse=True
            )
        }

        return InventorySummary(
            as_of=utc_now_iso(),
            total_skus=len(products),
            total_units=total_units,
            healthy_count=healthy_count,
            low_stock_count=low_stock_count,
            out_of_stock_count=out_of_stock_count,
            supplier_count=len(suppliers),
            total_wholesale_value=total_wholesale,
            total_retail_value=total_retail,
            potential_gross_margin=gross_margin,
            category_valuations=sorted_categories,
        )
