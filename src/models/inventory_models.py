"""Strongly-typed Decimal-backed domain models for inventory management."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import Any, Optional

MONEY_QUANT = Decimal("0.01")


def _to_money(value: Decimal | str | int) -> Decimal:
    """Convert canonical numeric input to 2-decimal-place Decimal without float drift."""
    if isinstance(value, Decimal):
        return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    return Decimal(str(value)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


class StockStatus(Enum):
    """Inventory health classification for an active SKU."""

    HEALTHY = "Healthy"
    LOW_STOCK = "Low Stock"
    OUT_OF_STOCK = "Out of Stock"


class MovementType(Enum):
    """Immutable stock ledger movement types."""

    STOCK_IN = "STOCK_IN"
    STOCK_OUT = "STOCK_OUT"
    ADJUSTMENT = "ADJUSTMENT"
    RETURN = "RETURN"
    DAMAGED = "DAMAGED"


@dataclass
class Supplier:
    """Vendor / wholesale supplier record linked to one or more product SKUs."""

    supplier_id: Optional[int]
    name: str
    contact_name: str = ""
    email: str = ""
    phone: str = ""
    lead_time_days: int = 5
    notes: str = ""

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        self.contact_name = self.contact_name.strip()
        self.email = self.email.strip()
        self.phone = self.phone.strip()
        self.notes = self.notes.strip()
        self.lead_time_days = int(self.lead_time_days)

    def to_dict(self) -> dict[str, Any]:
        return {
            "supplier_id": self.supplier_id,
            "name": self.name,
            "contact_name": self.contact_name,
            "email": self.email,
            "phone": self.phone,
            "lead_time_days": self.lead_time_days,
            "notes": self.notes,
        }


@dataclass
class ProductItem:
    """Tracked retail product SKU with exact Decimal pricing and threshold rules."""

    product_id: Optional[int]
    sku: str
    name: str
    category: str = "General"
    qty_on_hand: int = 0
    reorder_point: int = 10
    target_stock: int = 30
    unit_cost: Decimal = Decimal("0.00")
    sell_price: Decimal = Decimal("0.00")
    supplier_id: Optional[int] = None
    supplier_name: str = ""
    active: bool = True
    updated_at: str = ""

    def __post_init__(self) -> None:
        self.sku = self.sku.strip().upper()
        self.name = self.name.strip()
        self.category = self.category.strip() or "General"
        self.qty_on_hand = int(self.qty_on_hand)
        self.reorder_point = int(self.reorder_point)
        self.target_stock = int(self.target_stock)
        self.unit_cost = _to_money(self.unit_cost)
        self.sell_price = _to_money(self.sell_price)
        self.supplier_name = self.supplier_name.strip()
        self.active = bool(self.active)

    @property
    def status(self) -> StockStatus:
        """Return OUT_OF_STOCK if qty <= 0, LOW_STOCK if qty <= reorder_point, else HEALTHY."""
        if self.qty_on_hand <= 0:
            return StockStatus.OUT_OF_STOCK
        if self.qty_on_hand <= self.reorder_point:
            return StockStatus.LOW_STOCK
        return StockStatus.HEALTHY

    @property
    def wholesale_value(self) -> Decimal:
        """Total on-hand inventory value at wholesale unit cost."""
        return (Decimal(self.qty_on_hand) * self.unit_cost).quantize(
            MONEY_QUANT, rounding=ROUND_HALF_UP
        )

    @property
    def retail_value(self) -> Decimal:
        """Total on-hand inventory value at retail sell price."""
        return (Decimal(self.qty_on_hand) * self.sell_price).quantize(
            MONEY_QUANT, rounding=ROUND_HALF_UP
        )

    @property
    def unit_margin_pct(self) -> Decimal:
        """Gross margin percentage per unit: ((sell_price - unit_cost) / sell_price * 100)."""
        if self.sell_price <= Decimal("0.00"):
            return Decimal("0.00")
        margin = ((self.sell_price - self.unit_cost) / self.sell_price) * Decimal("100")
        return margin.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

    def to_dict(self) -> dict[str, Any]:
        return {
            "product_id": self.product_id,
            "sku": self.sku,
            "name": self.name,
            "category": self.category,
            "status": self.status.value,
            "qty_on_hand": self.qty_on_hand,
            "reorder_point": self.reorder_point,
            "target_stock": self.target_stock,
            "unit_cost": str(self.unit_cost),
            "sell_price": str(self.sell_price),
            "wholesale_value": str(self.wholesale_value),
            "retail_value": str(self.retail_value),
            "unit_margin_pct": str(self.unit_margin_pct),
            "supplier_id": self.supplier_id,
            "supplier_name": self.supplier_name,
            "active": self.active,
            "updated_at": self.updated_at,
        }


@dataclass
class StockMovement:
    """Immutable audit ledger entry for a single stock quantity change."""

    movement_id: Optional[int]
    product_id: int
    sku: str
    product_name: str
    movement_type: MovementType
    qty_delta: int
    qty_after: int
    unit_cost: Decimal = Decimal("0.00")
    reference: str = ""
    notes: str = ""
    created_at: str = ""

    def __post_init__(self) -> None:
        self.sku = self.sku.strip().upper()
        self.product_name = self.product_name.strip()
        if isinstance(self.movement_type, str):
            self.movement_type = MovementType(self.movement_type)
        self.qty_delta = int(self.qty_delta)
        self.qty_after = int(self.qty_after)
        self.unit_cost = _to_money(self.unit_cost)
        self.reference = self.reference.strip()
        self.notes = self.notes.strip()

    def to_dict(self) -> dict[str, Any]:
        return {
            "movement_id": self.movement_id,
            "product_id": self.product_id,
            "sku": self.sku,
            "product_name": self.product_name,
            "movement_type": self.movement_type.value,
            "qty_delta": self.qty_delta,
            "qty_after": self.qty_after,
            "unit_cost": str(self.unit_cost),
            "reference": self.reference,
            "notes": self.notes,
            "created_at": self.created_at,
        }


@dataclass
class AlertEvent:
    """Threshold alert event generated when a SKU hits LOW_STOCK or OUT_OF_STOCK."""

    alert_id: Optional[int]
    product_id: int
    sku: str
    product_name: str
    severity: StockStatus
    qty_on_hand: int
    reorder_point: int
    message: str
    acknowledged: bool = False
    created_at: str = ""

    def __post_init__(self) -> None:
        self.sku = self.sku.strip().upper()
        self.product_name = self.product_name.strip()
        if isinstance(self.severity, str):
            self.severity = StockStatus(self.severity)
        self.qty_on_hand = int(self.qty_on_hand)
        self.reorder_point = int(self.reorder_point)
        self.acknowledged = bool(self.acknowledged)

    def to_dict(self) -> dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "product_id": self.product_id,
            "sku": self.sku,
            "product_name": self.product_name,
            "severity": self.severity.value,
            "qty_on_hand": self.qty_on_hand,
            "reorder_point": self.reorder_point,
            "message": self.message,
            "acknowledged": self.acknowledged,
            "created_at": self.created_at,
        }


@dataclass
class RunoutForecast:
    """30-day outflow velocity and projected Days Until Stockout forecast."""

    product_id: int
    sku: str
    product_name: str
    qty_on_hand: int
    avg_daily_outflow: Decimal
    days_until_stockout: Optional[Decimal]
    supplier_lead_time_days: int
    lead_time_at_risk: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "product_id": self.product_id,
            "sku": self.sku,
            "product_name": self.product_name,
            "qty_on_hand": self.qty_on_hand,
            "avg_daily_outflow": str(self.avg_daily_outflow),
            "days_until_stockout": (
                str(self.days_until_stockout)
                if self.days_until_stockout is not None
                else None
            ),
            "supplier_lead_time_days": self.supplier_lead_time_days,
            "lead_time_at_risk": self.lead_time_at_risk,
        }


@dataclass
class PurchaseOrderLine:
    """Single SKU line item inside a supplier-grouped PurchaseOrderDraft."""

    product_id: int
    sku: str
    product_name: str
    qty_on_hand: int
    reorder_point: int
    target_stock: int
    order_qty: int
    unit_cost: Decimal
    line_total: Decimal

    def __post_init__(self) -> None:
        self.sku = self.sku.strip().upper()
        self.unit_cost = _to_money(self.unit_cost)
        self.line_total = _to_money(self.line_total)

    def to_dict(self) -> dict[str, Any]:
        return {
            "product_id": self.product_id,
            "sku": self.sku,
            "product_name": self.product_name,
            "qty_on_hand": self.qty_on_hand,
            "reorder_point": self.reorder_point,
            "target_stock": self.target_stock,
            "order_qty": self.order_qty,
            "unit_cost": str(self.unit_cost),
            "line_total": str(self.line_total),
        }


@dataclass
class PurchaseOrderDraft:
    """Auto-generated restock purchase order grouped by preferred supplier."""

    supplier_id: Optional[int]
    supplier_name: str
    supplier_email: str
    supplier_phone: str
    lead_time_days: int
    generated_at: str
    lines: list[PurchaseOrderLine] = field(default_factory=list)

    @property
    def total_units(self) -> int:
        return sum(line.order_qty for line in self.lines)

    @property
    def total_cost(self) -> Decimal:
        total = sum((line.line_total for line in self.lines), Decimal("0.00"))
        return total.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

    def to_dict(self) -> dict[str, Any]:
        return {
            "supplier_id": self.supplier_id,
            "supplier_name": self.supplier_name,
            "supplier_email": self.supplier_email,
            "supplier_phone": self.supplier_phone,
            "lead_time_days": self.lead_time_days,
            "generated_at": self.generated_at,
            "total_units": self.total_units,
            "total_cost": str(self.total_cost),
            "lines": [line.to_dict() for line in self.lines],
        }


@dataclass
class InventorySummary:
    """Aggregate retail valuation and health counts across all active SKUs."""

    as_of: str
    total_skus: int
    total_units: int
    healthy_count: int
    low_stock_count: int
    out_of_stock_count: int
    supplier_count: int
    total_wholesale_value: Decimal
    total_retail_value: Decimal
    potential_gross_margin: Decimal
    category_valuations: dict[str, Decimal] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of,
            "total_skus": self.total_skus,
            "total_units": self.total_units,
            "healthy_count": self.healthy_count,
            "low_stock_count": self.low_stock_count,
            "out_of_stock_count": self.out_of_stock_count,
            "supplier_count": self.supplier_count,
            "total_wholesale_value": str(self.total_wholesale_value),
            "total_retail_value": str(self.total_retail_value),
            "potential_gross_margin": str(self.potential_gross_margin),
            "category_valuations": {
                k: str(v) for k, v in self.category_valuations.items()
            },
        }
