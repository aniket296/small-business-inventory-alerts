"""5-Card Retail KPI Strip displaying SKUs/Units, Valuation, Low-Stock, Out-of-Stock, and Suppliers."""

from __future__ import annotations

import tkinter as tk

from src.gui import styles
from src.models.inventory_models import InventorySummary
from src.utils.config import format_money


class KpiCard(tk.Frame):
    """Single elevated retail metric card with colored accent top bar."""

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        accent_color: str,
    ) -> None:
        super().__init__(
            parent,
            bg=styles.BG_PANEL,
            highlightthickness=1,
            highlightbackground=styles.BORDER_COLOR,
        )
        # Top accent stripe
        tk.Frame(self, bg=accent_color, height=3).pack(fill="x", side="top")

        body = tk.Frame(self, bg=styles.BG_PANEL, padx=12, pady=8)
        body.pack(fill="both", expand=True)

        self.title_lbl = tk.Label(
            body,
            text=title.upper(),
            bg=styles.BG_PANEL,
            fg=styles.TEXT_MUTED,
            font=styles.FONT_KPI_LABEL,
            anchor="w",
        )
        self.title_lbl.pack(fill="x")

        self.value_lbl = tk.Label(
            body,
            text="0",
            bg=styles.BG_PANEL,
            fg=accent_color,
            font=styles.FONT_KPI_VALUE,
            anchor="w",
        )
        self.value_lbl.pack(fill="x", pady=(2, 0))

        self.sub_lbl = tk.Label(
            body,
            text="—",
            bg=styles.BG_PANEL,
            fg=styles.TEXT_MUTED,
            font=styles.FONT_SMALL,
            anchor="w",
        )
        self.sub_lbl.pack(fill="x", pady=(2, 0))

    def set_metric(self, value_text: str, subtitle_text: str) -> None:
        self.value_lbl.configure(text=value_text)
        self.sub_lbl.configure(text=subtitle_text)


class KpiStrip(tk.Frame):
    """Horizontal 5-card retail KPI strip."""

    def __init__(self, parent: tk.Misc, currency_symbol: str = "$") -> None:
        super().__init__(parent, bg=styles.BG_CANVAS)
        self.currency_symbol = currency_symbol

        for col in range(5):
            self.columnconfigure(col, weight=1, uniform="kpi")

        self.card_skus = KpiCard(self, "Total SKUs & Units", styles.ACCENT_SKY)
        self.card_skus.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        self.card_valuation = KpiCard(self, "Wholesale Valuation", styles.ACCENT_TEAL)
        self.card_valuation.grid(row=0, column=1, sticky="nsew", padx=6)

        self.card_low = KpiCard(self, "Low-Stock Warnings", styles.ACCENT_AMBER)
        self.card_low.grid(row=0, column=2, sticky="nsew", padx=6)

        self.card_out = KpiCard(self, "Out-of-Stock Critical", styles.ACCENT_CRIMSON)
        self.card_out.grid(row=0, column=3, sticky="nsew", padx=6)

        self.card_suppliers = KpiCard(self, "Active Suppliers", styles.ACCENT_SKY)
        self.card_suppliers.grid(row=0, column=4, sticky="nsew", padx=(6, 0))

    def update_kpis(self, summary: InventorySummary, pending_po_count: int = 0) -> None:
        """Refresh all 5 KPI cards from the latest InventorySummary."""
        self.card_skus.set_metric(
            f"{summary.total_skus} SKUs",
            f"{summary.total_units:,} total units on hand",
        )
        self.card_valuation.set_metric(
            format_money(summary.total_wholesale_value, self.currency_symbol),
            f"Retail: {format_money(summary.total_retail_value, self.currency_symbol)}",
        )
        self.card_low.set_metric(
            str(summary.low_stock_count),
            f"{summary.healthy_count} healthy SKUs",
        )
        self.card_out.set_metric(
            str(summary.out_of_stock_count),
            "Immediate restock required" if summary.out_of_stock_count > 0 else "Zero stockouts",
        )
        po_badge = (
            f"{pending_po_count} pending PO draft(s)"
            if pending_po_count > 0
            else "No restock POs needed"
        )
        self.card_suppliers.set_metric(
            str(summary.supplier_count),
            po_badge,
        )
