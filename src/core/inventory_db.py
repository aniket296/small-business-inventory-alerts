"""ACID SQLite Inventory Vault with WAL mode, foreign keys, and canonical Decimal storage."""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Optional

from src.models.inventory_models import (
    AlertEvent,
    MovementType,
    ProductItem,
    StockMovement,
    StockStatus,
    Supplier,
)
from src.utils.config import quantize_money


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted in ISO-8601 (YYYY-MM-DDTHH:MM:SSZ)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class InventoryDatabase:
    """Thread-safe ACID SQLite storage layer for suppliers, SKUs, movements, alerts, and settings."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            isolation_level=None,  # Explicit transaction control
        )
        self._conn.row_factory = sqlite3.Row
        self._configure_pragmas()
        self._create_schema()

    def _configure_pragmas(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode = WAL;")
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.execute("PRAGMA synchronous = NORMAL;")

    def _create_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS suppliers (
                    supplier_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    contact_name TEXT NOT NULL DEFAULT '',
                    email TEXT NOT NULL DEFAULT '',
                    phone TEXT NOT NULL DEFAULT '',
                    lead_time_days INTEGER NOT NULL DEFAULT 5,
                    notes TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS products (
                    product_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sku TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'General',
                    qty_on_hand INTEGER NOT NULL DEFAULT 0,
                    reorder_point INTEGER NOT NULL DEFAULT 10,
                    target_stock INTEGER NOT NULL DEFAULT 30,
                    unit_cost TEXT NOT NULL DEFAULT '0.00',
                    sell_price TEXT NOT NULL DEFAULT '0.00',
                    supplier_id INTEGER REFERENCES suppliers(supplier_id) ON DELETE SET NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS stock_movements (
                    movement_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
                    sku TEXT NOT NULL,
                    product_name TEXT NOT NULL,
                    movement_type TEXT NOT NULL,
                    qty_delta INTEGER NOT NULL,
                    qty_after INTEGER NOT NULL,
                    unit_cost TEXT NOT NULL DEFAULT '0.00',
                    reference TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS alert_events (
                    alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
                    sku TEXT NOT NULL,
                    product_name TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    qty_on_hand INTEGER NOT NULL,
                    reorder_point INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    acknowledged INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_products_sku ON products(sku);
                CREATE INDEX IF NOT EXISTS idx_movements_product_created
                    ON stock_movements(product_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_alerts_ack_product
                    ON alert_events(acknowledged, product_id);
                """
            )

    # ------------------------------------------------------------------
    # Row mappers
    # ------------------------------------------------------------------
    @staticmethod
    def _row_to_supplier(row: sqlite3.Row) -> Supplier:
        return Supplier(
            supplier_id=row["supplier_id"],
            name=row["name"],
            contact_name=row["contact_name"],
            email=row["email"],
            phone=row["phone"],
            lead_time_days=row["lead_time_days"],
            notes=row["notes"],
        )

    @staticmethod
    def _row_to_product(row: sqlite3.Row) -> ProductItem:
        return ProductItem(
            product_id=row["product_id"],
            sku=row["sku"],
            name=row["name"],
            category=row["category"],
            qty_on_hand=row["qty_on_hand"],
            reorder_point=row["reorder_point"],
            target_stock=row["target_stock"],
            unit_cost=Decimal(row["unit_cost"]),
            sell_price=Decimal(row["sell_price"]),
            supplier_id=row["supplier_id"],
            supplier_name=row["supplier_name"] or "",
            active=bool(row["active"]),
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_movement(row: sqlite3.Row) -> StockMovement:
        return StockMovement(
            movement_id=row["movement_id"],
            product_id=row["product_id"],
            sku=row["sku"],
            product_name=row["product_name"],
            movement_type=MovementType(row["movement_type"]),
            qty_delta=row["qty_delta"],
            qty_after=row["qty_after"],
            unit_cost=Decimal(row["unit_cost"]),
            reference=row["reference"],
            notes=row["notes"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _row_to_alert(row: sqlite3.Row) -> AlertEvent:
        return AlertEvent(
            alert_id=row["alert_id"],
            product_id=row["product_id"],
            sku=row["sku"],
            product_name=row["product_name"],
            severity=StockStatus(row["severity"]),
            qty_on_hand=row["qty_on_hand"],
            reorder_point=row["reorder_point"],
            message=row["message"],
            acknowledged=bool(row["acknowledged"]),
            created_at=row["created_at"],
        )

    # ------------------------------------------------------------------
    # Suppliers CRUD
    # ------------------------------------------------------------------
    def create_supplier(self, supplier: Supplier) -> Supplier:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cur = self._conn.execute(
                    """
                    INSERT INTO suppliers (name, contact_name, email, phone, lead_time_days, notes)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        supplier.name,
                        supplier.contact_name,
                        supplier.email,
                        supplier.phone,
                        supplier.lead_time_days,
                        supplier.notes,
                    ),
                )
                supplier_id = cur.lastrowid
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        return Supplier(
            supplier_id=supplier_id,
            name=supplier.name,
            contact_name=supplier.contact_name,
            email=supplier.email,
            phone=supplier.phone,
            lead_time_days=supplier.lead_time_days,
            notes=supplier.notes,
        )

    def get_supplier(self, supplier_id: int) -> Optional[Supplier]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM suppliers WHERE supplier_id = ?", (supplier_id,)
            ).fetchone()
            return self._row_to_supplier(row) if row else None

    def get_supplier_by_name(self, name: str) -> Optional[Supplier]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM suppliers WHERE LOWER(name) = LOWER(?)", (name.strip(),)
            ).fetchone()
            return self._row_to_supplier(row) if row else None

    def list_suppliers(self) -> list[Supplier]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM suppliers ORDER BY LOWER(name) ASC"
            ).fetchall()
            return [self._row_to_supplier(r) for r in rows]

    def delete_supplier(self, supplier_id: int) -> bool:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cur = self._conn.execute(
                    "DELETE FROM suppliers WHERE supplier_id = ?", (supplier_id,)
                )
                deleted = cur.rowcount > 0
                self._conn.execute("COMMIT")
                return deleted
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    # ------------------------------------------------------------------
    # Products CRUD
    # ------------------------------------------------------------------
    _PRODUCT_SELECT = """
        SELECT p.*, COALESCE(s.name, '') AS supplier_name
        FROM products p
        LEFT JOIN suppliers s ON p.supplier_id = s.supplier_id
    """

    def create_product(self, product: ProductItem) -> ProductItem:
        now = product.updated_at or utc_now_iso()
        unit_cost_str = str(quantize_money(product.unit_cost))
        sell_price_str = str(quantize_money(product.sell_price))

        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cur = self._conn.execute(
                    """
                    INSERT INTO products (
                        sku, name, category, qty_on_hand, reorder_point,
                        target_stock, unit_cost, sell_price, supplier_id,
                        active, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        product.sku,
                        product.name,
                        product.category,
                        product.qty_on_hand,
                        product.reorder_point,
                        product.target_stock,
                        unit_cost_str,
                        sell_price_str,
                        product.supplier_id,
                        1 if product.active else 0,
                        now,
                    ),
                )
                product_id = cur.lastrowid
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

        created = self.get_product(int(product_id))
        assert created is not None
        return created

    def update_product(self, product: ProductItem) -> ProductItem:
        if product.product_id is None:
            raise ValueError("product_id is required to update a product.")
        now = utc_now_iso()
        unit_cost_str = str(quantize_money(product.unit_cost))
        sell_price_str = str(quantize_money(product.sell_price))

        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cur = self._conn.execute(
                    """
                    UPDATE products
                    SET sku = ?, name = ?, category = ?, qty_on_hand = ?,
                        reorder_point = ?, target_stock = ?, unit_cost = ?,
                        sell_price = ?, supplier_id = ?, active = ?, updated_at = ?
                    WHERE product_id = ?
                    """,
                    (
                        product.sku,
                        product.name,
                        product.category,
                        product.qty_on_hand,
                        product.reorder_point,
                        product.target_stock,
                        unit_cost_str,
                        sell_price_str,
                        product.supplier_id,
                        1 if product.active else 0,
                        now,
                        product.product_id,
                    ),
                )
                if cur.rowcount == 0:
                    raise ValueError(f"Product ID {product.product_id} not found.")
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

        updated = self.get_product(product.product_id)
        assert updated is not None
        return updated

    def get_product(self, product_id: int) -> Optional[ProductItem]:
        with self._lock:
            row = self._conn.execute(
                f"{self._PRODUCT_SELECT} WHERE p.product_id = ?", (product_id,)
            ).fetchone()
            return self._row_to_product(row) if row else None

    def get_product_by_sku(self, sku: str) -> Optional[ProductItem]:
        normalized = sku.strip().upper()
        with self._lock:
            row = self._conn.execute(
                f"{self._PRODUCT_SELECT} WHERE p.sku = ?", (normalized,)
            ).fetchone()
            return self._row_to_product(row) if row else None

    def list_products(self, active_only: bool = True) -> list[ProductItem]:
        with self._lock:
            if active_only:
                rows = self._conn.execute(
                    f"{self._PRODUCT_SELECT} WHERE p.active = 1 ORDER BY p.sku ASC"
                ).fetchall()
            else:
                rows = self._conn.execute(
                    f"{self._PRODUCT_SELECT} ORDER BY p.sku ASC"
                ).fetchall()
            return [self._row_to_product(r) for r in rows]

    def delete_product(self, product_id: int) -> bool:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cur = self._conn.execute(
                    "DELETE FROM products WHERE product_id = ?", (product_id,)
                )
                deleted = cur.rowcount > 0
                self._conn.execute("COMMIT")
                return deleted
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    # ------------------------------------------------------------------
    # Atomic Stock Movements
    # ------------------------------------------------------------------
    def record_movement_atomic(
        self,
        product_id: int,
        movement_type: MovementType,
        qty_delta: int,
        reference: str = "",
        notes: str = "",
        created_at: Optional[str] = None,
    ) -> tuple[ProductItem, StockMovement]:
        """Atomically update product qty_on_hand and append an immutable stock_movements row."""
        timestamp = created_at or utc_now_iso()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    f"{self._PRODUCT_SELECT} WHERE p.product_id = ?", (product_id,)
                ).fetchone()
                if row is None:
                    raise ValueError(f"Product ID {product_id} does not exist.")

                current_qty = int(row["qty_on_hand"])
                new_qty = current_qty + int(qty_delta)
                if new_qty < 0:
                    raise ValueError(
                        f"Insufficient stock for SKU '{row['sku']}': "
                        f"available {current_qty}, requested change {qty_delta}."
                    )

                self._conn.execute(
                    "UPDATE products SET qty_on_hand = ?, updated_at = ? WHERE product_id = ?",
                    (new_qty, timestamp, product_id),
                )

                cur = self._conn.execute(
                    """
                    INSERT INTO stock_movements (
                        product_id, sku, product_name, movement_type,
                        qty_delta, qty_after, unit_cost, reference, notes, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        product_id,
                        row["sku"],
                        row["name"],
                        movement_type.value,
                        int(qty_delta),
                        new_qty,
                        row["unit_cost"],
                        reference.strip(),
                        notes.strip(),
                        timestamp,
                    ),
                )
                movement_id = cur.lastrowid

                updated_row = self._conn.execute(
                    f"{self._PRODUCT_SELECT} WHERE p.product_id = ?", (product_id,)
                ).fetchone()
                mov_row = self._conn.execute(
                    "SELECT * FROM stock_movements WHERE movement_id = ?", (movement_id,)
                ).fetchone()

                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

        assert updated_row is not None and mov_row is not None
        return self._row_to_product(updated_row), self._row_to_movement(mov_row)

    def list_movements(
        self,
        limit: Optional[int] = None,
        product_id: Optional[int] = None,
        movement_type: Optional[MovementType] = None,
        since_iso: Optional[str] = None,
    ) -> list[StockMovement]:
        clauses: list[str] = []
        params: list[object] = []
        if product_id is not None:
            clauses.append("product_id = ?")
            params.append(product_id)
        if movement_type is not None:
            clauses.append("movement_type = ?")
            params.append(movement_type.value)
        if since_iso is not None:
            clauses.append("created_at >= ?")
            params.append(since_iso)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        limit_sql = f"LIMIT {int(limit)}" if limit is not None else ""
        query = (
            f"SELECT * FROM stock_movements {where_sql} "
            f"ORDER BY created_at DESC, movement_id DESC {limit_sql}"
        )
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
            return [self._row_to_movement(r) for r in rows]

    # ------------------------------------------------------------------
    # Alert Events
    # ------------------------------------------------------------------
    def insert_alert_event(self, alert: AlertEvent) -> AlertEvent:
        timestamp = alert.created_at or utc_now_iso()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cur = self._conn.execute(
                    """
                    INSERT INTO alert_events (
                        product_id, sku, product_name, severity,
                        qty_on_hand, reorder_point, message, acknowledged, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        alert.product_id,
                        alert.sku,
                        alert.product_name,
                        alert.severity.value,
                        alert.qty_on_hand,
                        alert.reorder_point,
                        alert.message,
                        1 if alert.acknowledged else 0,
                        timestamp,
                    ),
                )
                alert_id = cur.lastrowid
                row = self._conn.execute(
                    "SELECT * FROM alert_events WHERE alert_id = ?", (alert_id,)
                ).fetchone()
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        assert row is not None
        return self._row_to_alert(row)

    def list_alert_events(
        self, unacknowledged_only: bool = False, limit: Optional[int] = None
    ) -> list[AlertEvent]:
        where_sql = "WHERE acknowledged = 0" if unacknowledged_only else ""
        limit_sql = f"LIMIT {int(limit)}" if limit is not None else ""
        query = (
            f"SELECT * FROM alert_events {where_sql} "
            f"ORDER BY acknowledged ASC, created_at DESC, alert_id DESC {limit_sql}"
        )
        with self._lock:
            rows = self._conn.execute(query).fetchall()
            return [self._row_to_alert(r) for r in rows]

    def acknowledge_alert(self, alert_id: int) -> bool:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cur = self._conn.execute(
                    "UPDATE alert_events SET acknowledged = 1 WHERE alert_id = ?",
                    (alert_id,),
                )
                updated = cur.rowcount > 0
                self._conn.execute("COMMIT")
                return updated
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def acknowledge_all_alerts(self) -> int:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cur = self._conn.execute(
                    "UPDATE alert_events SET acknowledged = 1 WHERE acknowledged = 0"
                )
                count = cur.rowcount
                self._conn.execute("COMMIT")
                return count
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    # ------------------------------------------------------------------
    # App Settings
    # ------------------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
            return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    """
                    INSERT INTO app_settings (key, value) VALUES (?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (key, str(value)),
                )
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    def clear_all_data(self) -> None:
        """Remove all operational rows (alerts, movements, products, suppliers)."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute("DELETE FROM alert_events")
                self._conn.execute("DELETE FROM stock_movements")
                self._conn.execute("DELETE FROM products")
                self._conn.execute("DELETE FROM suppliers")
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None  # type: ignore[assignment]
