"""One-click demo retail store seeder with realistic 25-day sales velocity and threshold alerts."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from src.core.inventory_db import InventoryDatabase
from src.core.inventory_engine import InventoryEngine
from src.core.threshold_alert_engine import ThresholdAlertEngine
from src.models.inventory_models import MovementType, ProductItem, Supplier


def _iso_days_ago(days_ago: int, hour: int = 10) -> str:
    dt = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return dt.replace(hour=hour, minute=15, second=0, microsecond=0).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def seed_demo_store(
    db: InventoryDatabase,
    engine: InventoryEngine,
    alert_engine: ThresholdAlertEngine,
) -> dict[str, Any]:
    """Clear existing data and seed a realistic local hardware & coffee-equipment retail store.

    Seeds:
    - 4 suppliers (lead times: 3, 5, 7, 10 days)
    - 18 SKUs across 4 categories (Hardware, Coffee Gear, Consumables, Electrical)
    - Trailing 25-day STOCK_IN / STOCK_OUT history for accurate runout velocity forecasts
    - Exactly 4 SKUs in LOW_STOCK and 2 SKUs in OUT_OF_STOCK (12 HEALTHY)
    """
    db.clear_all_data()
    alert_engine.reset_cooldown()

    suppliers_spec = [
        Supplier(
            None,
            "Apex Hardware Distributors",
            "Marcus Vance",
            "orders@apexhardware.example",
            "(555) 234-8910",
            3,
            "Fast local next-3-day hardware delivery.",
        ),
        Supplier(
            None,
            "RoastCraft Wholesale",
            "Elena Morales",
            "wholesale@roastcraft.example",
            "(555) 482-1190",
            5,
            "Specialty espresso tools and barista accessories.",
        ),
        Supplier(
            None,
            "Metro Packaging Supply",
            "David Chen",
            "supply@metropack.example",
            "(555) 619-3304",
            7,
            "Kraft cups, paper filters, and retail bags.",
        ),
        Supplier(
            None,
            "VoltEdge Components",
            "Priya Nair",
            "sales@voltedge.example",
            "(555) 774-5521",
            10,
            "Commercial switches, relays, and power cords.",
        ),
    ]

    supplier_map: dict[str, int] = {}
    for sup in suppliers_spec:
        created = engine.add_supplier(sup)
        assert created.supplier_id is not None
        supplier_map[created.name] = created.supplier_id

    # Tuple format:
    # (sku, name, category, opening_qty, reorder_pt, target_stock, unit_cost, sell_price, supplier_name, outflows_list)
    # outflows_list: list of (days_ago, qty_out, ref)
    catalog_spec = [
        # --- OUT OF STOCK (2 SKUs) ---
        (
            "CG-FILT-100",
            "V60 Bleached Paper Filters (100pk)",
            "Consumables",
            45,
            20,
            80,
            Decimal("3.80"),
            Decimal("8.99"),
            "Metro Packaging Supply",
            [(20, 15, "POS-810"), (12, 18, "POS-842"), (3, 12, "POS-891")],  # final = 0
        ),
        (
            "EL-CORD-6FT",
            "Heavy-Duty Braided Power Cord 6ft",
            "Electrical",
            22,
            10,
            35,
            Decimal("6.40"),
            Decimal("16.50"),
            "VoltEdge Components",
            [(19, 8, "POS-814"), (10, 9, "POS-856"), (2, 5, "POS-898")],  # final = 0
        ),
        # --- LOW STOCK (4 SKUs) ---
        (
            "CG-TAMP-58",
            "Calibrated 58mm Espresso Tamper",
            "Coffee Gear",
            24,
            10,
            30,
            Decimal("18.50"),
            Decimal("42.00"),
            "RoastCraft Wholesale",
            [(22, 7, "POS-803"), (13, 6, "POS-838"), (4, 6, "POS-885")],  # final = 5 (<= 10)
        ),
        (
            "HW-BRAS-VALV",
            "1/2-Inch Brass Ball Valve",
            "Hardware",
            32,
            15,
            45,
            Decimal("5.25"),
            Decimal("12.95"),
            "Apex Hardware Distributors",
            [(21, 9, "POS-807"), (11, 10, "POS-849"), (3, 5, "POS-890")],  # final = 8 (<= 15)
        ),
        (
            "CN-CUP-12OZ",
            "Double-Wall 12oz Kraft Cups (50pk)",
            "Consumables",
            50,
            25,
            100,
            Decimal("6.10"),
            Decimal("14.50"),
            "Metro Packaging Supply",
            [(23, 14, "POS-801"), (14, 16, "POS-835"), (5, 11, "POS-880")],  # final = 9 (<= 25)
        ),
        (
            "EL-RELY-24V",
            "24V Industrial Control Relay",
            "Electrical",
            18,
            8,
            25,
            Decimal("9.75"),
            Decimal("22.00"),
            "VoltEdge Components",
            [(18, 5, "POS-820"), (9, 5, "POS-861"), (2, 4, "POS-897")],  # final = 4 (<= 8)
        ),
        # --- HEALTHY (12 SKUs) ---
        (
            "HW-HEX-SET",
            "Metric Hex Key Wrench Set (9pc)",
            "Hardware",
            48,
            12,
            40,
            Decimal("7.20"),
            Decimal("17.99"),
            "Apex Hardware Distributors",
            [(20, 6, "POS-809"), (8, 5, "POS-866")],  # final = 37
        ),
        (
            "HW-TAPE-25",
            "25ft Magnetic Locking Tape Measure",
            "Hardware",
            40,
            10,
            35,
            Decimal("6.80"),
            Decimal("15.99"),
            "Apex Hardware Distributors",
            [(17, 5, "POS-824"), (6, 4, "POS-875")],  # final = 31
        ),
        (
            "HW-CLAMP-6",
            "6-Inch Quick-Grip Bar Clamp",
            "Hardware",
            36,
            10,
            30,
            Decimal("8.90"),
            Decimal("19.95"),
            "Apex Hardware Distributors",
            [(15, 4, "POS-831"), (5, 4, "POS-881")],  # final = 28
        ),
        (
            "HW-DRIL-BIT",
            "Titanium Twist Drill Bit Kit (15pc)",
            "Hardware",
            30,
            8,
            25,
            Decimal("14.00"),
            Decimal("32.50"),
            "Apex Hardware Distributors",
            [(16, 4, "POS-828"), (4, 3, "POS-886")],  # final = 23
        ),
        (
            "CG-PITCH-20",
            "20oz Stainless Milk Frothing Pitcher",
            "Coffee Gear",
            38,
            10,
            35,
            Decimal("9.40"),
            Decimal("24.00"),
            "RoastCraft Wholesale",
            [(21, 5, "POS-806"), (9, 5, "POS-860")],  # final = 28
        ),
        (
            "CG-SCAL-01",
            "0.1g Precision Barista Drip Scale",
            "Coffee Gear",
            28,
            8,
            24,
            Decimal("21.00"),
            Decimal("49.99"),
            "RoastCraft Wholesale",
            [(19, 3, "POS-815"), (7, 3, "POS-871")],  # final = 22
        ),
        (
            "CG-KNOCK-BX",
            "Countertop Espresso Knock Box",
            "Coffee Gear",
            30,
            8,
            25,
            Decimal("11.20"),
            Decimal("26.50"),
            "RoastCraft Wholesale",
            [(14, 4, "POS-836"), (3, 3, "POS-892")],  # final = 23
        ),
        (
            "CG-BRUSH-GH",
            "Grouphead Cleaning Brush",
            "Coffee Gear",
            55,
            15,
            50,
            Decimal("2.95"),
            Decimal("7.50"),
            "RoastCraft Wholesale",
            [(18, 8, "POS-819"), (6, 6, "POS-876")],  # final = 41
        ),
        (
            "CN-LID-12OZ",
            "Sip-Through Compostable Lids (100pk)",
            "Consumables",
            90,
            25,
            90,
            Decimal("4.20"),
            Decimal("9.99"),
            "Metro Packaging Supply",
            [(22, 12, "POS-804"), (10, 14, "POS-855")],  # final = 64
        ),
        (
            "CN-BAG-KRF",
            "Retail Kraft Carry Bags w/ Handles (50pk)",
            "Consumables",
            65,
            20,
            60,
            Decimal("8.50"),
            Decimal("19.00"),
            "Metro Packaging Supply",
            [(16, 10, "POS-829"), (5, 9, "POS-882")],  # final = 46
        ),
        (
            "EL-SWIT-TOG",
            "20A Heavy-Duty Toggle Switch",
            "Electrical",
            50,
            12,
            40,
            Decimal("3.10"),
            Decimal("8.25"),
            "VoltEdge Components",
            [(20, 6, "POS-811"), (7, 5, "POS-872")],  # final = 39
        ),
        (
            "EL-FUSE-15A",
            "15A Ceramic Cartridge Fuses (10pk)",
            "Electrical",
            44,
            12,
            40,
            Decimal("4.60"),
            Decimal("11.50"),
            "VoltEdge Components",
            [(13, 5, "POS-839"), (2, 4, "POS-896")],  # final = 35
        ),
    ]

    for (
        sku,
        name,
        category,
        opening_qty,
        reorder_pt,
        target_stock,
        unit_cost,
        sell_price,
        supplier_name,
        outflows,
    ) in catalog_spec:
        engine.add_product(
            ProductItem(
                product_id=None,
                sku=sku,
                name=name,
                category=category,
                qty_on_hand=opening_qty,
                reorder_point=reorder_pt,
                target_stock=target_stock,
                unit_cost=unit_cost,
                sell_price=sell_price,
                supplier_id=supplier_map[supplier_name],
            ),
            initial_note="Demo Store Opening Inventory",
            created_at=_iso_days_ago(25, hour=9),
        )
        for days_ago, qty_out, ref in outflows:
            engine.record_stock_movement(
                sku=sku,
                movement_type=MovementType.STOCK_OUT,
                quantity=qty_out,
                reference=ref,
                notes="Counter POS retail sale",
                created_at=_iso_days_ago(days_ago, hour=14),
            )

    eval_result = alert_engine.evaluate_thresholds(trigger_audio=False, muted=True)

    return {
        "suppliers_count": len(db.list_suppliers()),
        "products_count": len(db.list_products()),
        "movements_count": len(db.list_movements()),
        "active_alerts_count": len(eval_result["active_alerts"]),
    }
