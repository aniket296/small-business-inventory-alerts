"""5-Tab Retail Inventory & Alert Workspace (Catalog, Alerts/POs, Audit Log, Suppliers, Forecast)."""

from __future__ import annotations

import tkinter as tk
from decimal import Decimal
from tkinter import messagebox, ttk
from typing import Callable, Optional

from src.core.purchase_order_engine import PurchaseOrderEngine
from src.gui import styles
from src.models.inventory_models import (
    AlertEvent,
    InventorySummary,
    MovementType,
    ProductItem,
    PurchaseOrderDraft,
    RunoutForecast,
    StockMovement,
    StockStatus,
    Supplier,
)
from src.utils.config import format_money, quantize_money


def _attach_scrollbars(parent: tk.Misc, tree: ttk.Treeview) -> None:
    ysb = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
    xsb = ttk.Scrollbar(parent, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
    tree.grid(row=0, column=0, sticky="nsew")
    ysb.grid(row=0, column=1, sticky="ns")
    xsb.grid(row=1, column=0, sticky="ew")
    parent.rowconfigure(0, weight=1)
    parent.columnconfigure(0, weight=1)


class InventoryTabsWorkspace(ttk.Notebook):
    """5-tab ttk.Notebook workspace for catalog, alerts/POs, movements, suppliers, and runout."""

    def __init__(
        self,
        parent: tk.Misc,
        currency_symbol: str,
        on_apply_movement: Callable[[str, MovementType, int, str], None],
        on_add_product: Callable[[ProductItem], None],
        on_ack_alert: Callable[[int], None],
        on_ack_all_alerts: Callable[[], None],
        on_export_po_csv: Callable[[PurchaseOrderDraft], None],
        on_export_po_txt: Callable[[PurchaseOrderDraft], None],
        on_add_supplier: Callable[[Supplier], None],
        on_delete_supplier: Callable[[int], None],
    ) -> None:
        super().__init__(parent)
        self.currency_symbol = currency_symbol
        self._on_apply_movement = on_apply_movement
        self._on_add_product = on_add_product
        self._on_ack_alert = on_ack_alert
        self._on_ack_all_alerts = on_ack_all_alerts
        self._on_export_po_csv = on_export_po_csv
        self._on_export_po_txt = on_export_po_txt
        self._on_add_supplier = on_add_supplier
        self._on_delete_supplier = on_delete_supplier
        self._po_formatter = PurchaseOrderEngine()

        self._all_products: list[ProductItem] = []
        self._all_movements: list[StockMovement] = []
        self._all_suppliers: list[Supplier] = []
        self._po_drafts: list[PurchaseOrderDraft] = []
        self._supplier_name_to_id: dict[str, int] = {}

        self._build_tab_catalog()
        self._build_tab_alerts_pos()
        self._build_tab_movements()
        self._build_tab_suppliers()
        self._build_tab_forecast()

    def select_alerts_tab(self) -> None:
        """Switch directly to Tab 2 (Active Alerts & Auto-Restock POs)."""
        self.select(1)

    # ------------------------------------------------------------------
    # Tab 1: Product Catalog & Quick-Adjust
    # ------------------------------------------------------------------
    def _build_tab_catalog(self) -> None:
        tab = tk.Frame(self, bg=styles.BG_CANVAS, padx=8, pady=8)
        self.add(tab, text="📦 Product Catalog & Quick-Adjust")

        # Top: Rapid SKU Quick-Adjust & Filter bar
        top_bar = tk.Frame(
            tab,
            bg=styles.BG_PANEL,
            highlightthickness=1,
            highlightbackground=styles.BORDER_COLOR,
            padx=10,
            pady=8,
        )
        top_bar.pack(fill="x", pady=(0, 6))

        tk.Label(top_bar, text="SKU:", bg=styles.BG_PANEL, fg=styles.TEXT_MUTED, font=styles.FONT_SMALL).pack(side="left", padx=(0, 4))
        self.qa_sku_var = tk.StringVar()
        self.qa_sku_combo = ttk.Combobox(top_bar, textvariable=self.qa_sku_var, width=14)
        self.qa_sku_combo.pack(side="left", padx=(0, 8))

        tk.Label(top_bar, text="Type:", bg=styles.BG_PANEL, fg=styles.TEXT_MUTED, font=styles.FONT_SMALL).pack(side="left", padx=(0, 4))
        self.qa_type_var = tk.StringVar(value=MovementType.STOCK_OUT.value)
        ttk.Combobox(
            top_bar,
            textvariable=self.qa_type_var,
            values=[m.value for m in MovementType],
            state="readonly",
            width=12,
        ).pack(side="left", padx=(0, 8))

        tk.Label(top_bar, text="Qty:", bg=styles.BG_PANEL, fg=styles.TEXT_MUTED, font=styles.FONT_SMALL).pack(side="left", padx=(0, 4))
        self.qa_qty_var = tk.StringVar(value="1")
        ttk.Entry(top_bar, textvariable=self.qa_qty_var, width=6).pack(side="left", padx=(0, 8))

        tk.Label(top_bar, text="Ref:", bg=styles.BG_PANEL, fg=styles.TEXT_MUTED, font=styles.FONT_SMALL).pack(side="left", padx=(0, 4))
        self.qa_ref_var = tk.StringVar()
        ttk.Entry(top_bar, textvariable=self.qa_ref_var, width=12).pack(side="left", padx=(0, 8))

        ttk.Button(
            top_bar,
            text="⚡ Apply Movement",
            style="Primary.TButton",
            command=self._handle_apply_movement,
        ).pack(side="left", padx=(0, 12))

        # Right side: Search & Status Filter
        self.cat_status_var = tk.StringVar(value="All")
        status_cb = ttk.Combobox(
            top_bar,
            textvariable=self.cat_status_var,
            values=["All", "Healthy", "Low Stock", "Out of Stock"],
            state="readonly",
            width=12,
        )
        status_cb.pack(side="right")
        status_cb.bind("<<ComboboxSelected>>", lambda _e: self._render_catalog_rows())

        tk.Label(top_bar, text="Status:", bg=styles.BG_PANEL, fg=styles.TEXT_MUTED, font=styles.FONT_SMALL).pack(side="right", padx=(8, 4))

        self.cat_search_var = tk.StringVar()
        search_entry = ttk.Entry(top_bar, textvariable=self.cat_search_var, width=18)
        search_entry.pack(side="right")
        self.cat_search_var.trace_add("write", lambda *_a: self._render_catalog_rows())
        tk.Label(top_bar, text="Search:", bg=styles.BG_PANEL, fg=styles.TEXT_MUTED, font=styles.FONT_SMALL).pack(side="right", padx=(0, 4))

        # Middle: Catalog Treeview
        tree_wrap = tk.Frame(tab, bg=styles.BG_PANEL)
        tree_wrap.pack(fill="both", expand=True, pady=(0, 6))

        cols = ("sku", "name", "category", "status", "qty", "reorder", "target", "cost", "price", "wholesale", "supplier")
        self.catalog_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", selectmode="browse")
        headings = [
            ("sku", "SKU", 110, "w"),
            ("name", "Name", 220, "w"),
            ("category", "Category", 105, "w"),
            ("status", "Status", 95, "center"),
            ("qty", "Qty", 60, "e"),
            ("reorder", "Reorder Pt", 78, "e"),
            ("target", "Target", 65, "e"),
            ("cost", "Cost", 82, "e"),
            ("price", "Price", 82, "e"),
            ("wholesale", "Wholesale Val", 105, "e"),
            ("supplier", "Supplier", 160, "w"),
        ]
        for cid, text, width, anchor in headings:
            self.catalog_tree.heading(cid, text=text)
            self.catalog_tree.column(cid, width=width, anchor=anchor, minwidth=50)

        self.catalog_tree.tag_configure("low", background=styles.ROW_LOW_BG, foreground=styles.ACCENT_AMBER)
        self.catalog_tree.tag_configure("out", background=styles.ROW_OUT_BG, foreground=styles.ACCENT_CRIMSON)
        self.catalog_tree.tag_configure("healthy", background=styles.ROW_EVEN_BG, foreground=styles.TEXT_PRIMARY)
        self.catalog_tree.bind("<<TreeviewSelect>>", self._on_catalog_select)
        _attach_scrollbars(tree_wrap, self.catalog_tree)

        # Bottom: Compact Add New Product Form
        add_bar = tk.Frame(
            tab,
            bg=styles.BG_PANEL,
            highlightthickness=1,
            highlightbackground=styles.BORDER_COLOR,
            padx=10,
            pady=8,
        )
        add_bar.pack(fill="x")

        fields = [
            ("SKU", "add_sku", 10, ""),
            ("Name", "add_name", 18, ""),
            ("Category", "add_cat", 11, "General"),
            ("Qty", "add_qty", 5, "0"),
            ("Reorder", "add_reorder", 5, "10"),
            ("Target", "add_target", 5, "30"),
            ("Cost", "add_cost", 7, "0.00"),
            ("Price", "add_price", 7, "0.00"),
        ]
        self._add_vars: dict[str, tk.StringVar] = {}
        for label, key, width, default in fields:
            tk.Label(add_bar, text=f"{label}:", bg=styles.BG_PANEL, fg=styles.TEXT_MUTED, font=styles.FONT_SMALL).pack(side="left", padx=(0, 3))
            var = tk.StringVar(value=default)
            self._add_vars[key] = var
            ttk.Entry(add_bar, textvariable=var, width=width).pack(side="left", padx=(0, 6))

        tk.Label(add_bar, text="Supplier:", bg=styles.BG_PANEL, fg=styles.TEXT_MUTED, font=styles.FONT_SMALL).pack(side="left", padx=(0, 3))
        self.add_supplier_var = tk.StringVar(value="(None)")
        self.add_supplier_combo = ttk.Combobox(
            add_bar, textvariable=self.add_supplier_var, state="readonly", width=18
        )
        self.add_supplier_combo.pack(side="left", padx=(0, 8))

        ttk.Button(
            add_bar,
            text="+ Add SKU",
            style="Primary.TButton",
            command=self._handle_add_product,
        ).pack(side="right")

    def _on_catalog_select(self, _event: tk.Event) -> None:
        sel = self.catalog_tree.selection()
        if not sel:
            return
        values = self.catalog_tree.item(sel[0], "values")
        if values:
            self.qa_sku_var.set(str(values[0]))

    def _handle_apply_movement(self) -> None:
        sku = self.qa_sku_var.get().strip().upper()
        if not sku:
            messagebox.showwarning("Missing SKU", "Please enter or select a SKU first.")
            return
        try:
            mtype = MovementType(self.qa_type_var.get())
            qty = int(self.qa_qty_var.get().strip())
        except ValueError:
            messagebox.showerror("Invalid Input", "Quantity must be a whole integer.")
            return
        ref = self.qa_ref_var.get().strip()
        self._on_apply_movement(sku, mtype, qty, ref)

    def _handle_add_product(self) -> None:
        try:
            sku = self._add_vars["add_sku"].get().strip().upper()
            name = self._add_vars["add_name"].get().strip()
            category = self._add_vars["add_cat"].get().strip() or "General"
            qty = int(self._add_vars["add_qty"].get().strip())
            reorder = int(self._add_vars["add_reorder"].get().strip())
            target = int(self._add_vars["add_target"].get().strip())
            cost = quantize_money(self._add_vars["add_cost"].get().strip())
            price = quantize_money(self._add_vars["add_price"].get().strip())
            sup_name = self.add_supplier_var.get()
            sup_id = self._supplier_name_to_id.get(sup_name)
        except Exception as exc:
            messagebox.showerror("Invalid Product Data", str(exc))
            return

        item = ProductItem(
            product_id=None,
            sku=sku,
            name=name,
            category=category,
            qty_on_hand=qty,
            reorder_point=reorder,
            target_stock=target,
            unit_cost=cost,
            sell_price=price,
            supplier_id=sup_id,
        )
        self._on_add_product(item)
        self._add_vars["add_sku"].set("")
        self._add_vars["add_name"].set("")

    # ------------------------------------------------------------------
    # Tab 2: Active Alerts & Auto-Restock POs
    # ------------------------------------------------------------------
    def _build_tab_alerts_pos(self) -> None:
        tab = tk.Frame(self, bg=styles.BG_CANVAS, padx=8, pady=8)
        self.add(tab, text="🚨 Active Alerts & Auto-Restock POs")
        tab.rowconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)
        tab.columnconfigure(0, weight=1)

        # Top section: Active Threshold Alerts
        alerts_box = tk.Frame(tab, bg=styles.BG_PANEL, highlightthickness=1, highlightbackground=styles.BORDER_COLOR, padx=8, pady=6)
        alerts_box.grid(row=0, column=0, sticky="nsew", pady=(0, 6))

        hdr1 = tk.Frame(alerts_box, bg=styles.BG_PANEL)
        hdr1.pack(fill="x", pady=(0, 4))
        tk.Label(hdr1, text="Active Threshold Alerts", bg=styles.BG_PANEL, fg=styles.ACCENT_AMBER, font=styles.FONT_SUBTITLE).pack(side="left")
        ttk.Button(hdr1, text="✅ Acknowledge All", command=self._on_ack_all_alerts).pack(side="right", padx=(6, 0))
        ttk.Button(hdr1, text="✅ Acknowledge Selected", style="Amber.TButton", command=self._handle_ack_selected).pack(side="right")

        alert_wrap = tk.Frame(alerts_box, bg=styles.BG_PANEL)
        alert_wrap.pack(fill="both", expand=True)

        acols = ("severity", "sku", "product", "on_hand", "reorder", "message", "status")
        self.alerts_tree = ttk.Treeview(alert_wrap, columns=acols, show="headings", selectmode="browse")
        for cid, text, width, anchor in [
            ("severity", "Severity", 105, "center"),
            ("sku", "SKU", 110, "w"),
            ("product", "Product", 210, "w"),
            ("on_hand", "On Hand", 72, "e"),
            ("reorder", "Reorder Pt", 80, "e"),
            ("message", "Message", 420, "w"),
            ("status", "Status", 95, "center"),
        ]:
            self.alerts_tree.heading(cid, text=text)
            self.alerts_tree.column(cid, width=width, anchor=anchor)

        self.alerts_tree.tag_configure("out", background=styles.ROW_OUT_BG, foreground=styles.ACCENT_CRIMSON)
        self.alerts_tree.tag_configure("low", background=styles.ROW_LOW_BG, foreground=styles.ACCENT_AMBER)
        self.alerts_tree.tag_configure("ack", background=styles.ROW_ODD_BG, foreground=styles.TEXT_MUTED)
        _attach_scrollbars(alert_wrap, self.alerts_tree)

        # Bottom section: Supplier Auto-Restock PO Drafts + Slip Preview
        po_box = tk.Frame(tab, bg=styles.BG_PANEL, highlightthickness=1, highlightbackground=styles.BORDER_COLOR, padx=8, pady=6)
        po_box.grid(row=1, column=0, sticky="nsew")

        hdr2 = tk.Frame(po_box, bg=styles.BG_PANEL)
        hdr2.pack(fill="x", pady=(0, 4))
        tk.Label(hdr2, text="Supplier Auto-Restock Purchase Order Drafts", bg=styles.BG_PANEL, fg=styles.ACCENT_TEAL, font=styles.FONT_SUBTITLE).pack(side="left")
        ttk.Button(hdr2, text="📝 Export Selected PO (TXT)", command=self._handle_export_po_txt).pack(side="right", padx=(6, 0))
        ttk.Button(hdr2, text="📄 Export Selected PO (CSV)", style="Primary.TButton", command=self._handle_export_po_csv).pack(side="right")

        split = tk.Frame(po_box, bg=styles.BG_PANEL)
        split.pack(fill="both", expand=True)
        split.columnconfigure(0, weight=3)
        split.columnconfigure(1, weight=2)
        split.rowconfigure(0, weight=1)

        po_wrap = tk.Frame(split, bg=styles.BG_PANEL)
        po_wrap.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        pcols = ("supplier", "email", "lead_time", "skus", "units", "cost")
        self.po_tree = ttk.Treeview(po_wrap, columns=pcols, show="headings", selectmode="browse")
        for cid, text, width, anchor in [
            ("supplier", "Supplier", 175, "w"),
            ("email", "Email", 180, "w"),
            ("lead_time", "Lead Time", 78, "center"),
            ("skus", "SKUs to Order", 90, "e"),
            ("units", "Total Units", 82, "e"),
            ("cost", "Est. Wholesale Cost", 125, "e"),
        ]:
            self.po_tree.heading(cid, text=text)
            self.po_tree.column(cid, width=width, anchor=anchor)

        self.po_tree.bind("<<TreeviewSelect>>", self._on_po_select)
        _attach_scrollbars(po_wrap, self.po_tree)

        self.po_preview = tk.Text(
            split,
            bg=styles.BG_CANVAS,
            fg=styles.TEXT_PRIMARY,
            font=(styles.FONT_MONO, 8),
            relief="flat",
            highlightthickness=1,
            highlightbackground=styles.BORDER_COLOR,
            wrap="none",
            state="disabled",
        )
        self.po_preview.grid(row=0, column=1, sticky="nsew")

    def _handle_ack_selected(self) -> None:
        sel = self.alerts_tree.selection()
        if not sel:
            messagebox.showinfo("No Selection", "Select an alert row to acknowledge.")
            return
        try:
            alert_id = int(sel[0])
        except ValueError:
            return
        self._on_ack_alert(alert_id)

    def _get_selected_po(self) -> Optional[PurchaseOrderDraft]:
        sel = self.po_tree.selection()
        if not sel:
            return None
        try:
            idx = int(sel[0])
            return self._po_drafts[idx]
        except (ValueError, IndexError):
            return None

    def _on_po_select(self, _event: tk.Event) -> None:
        draft = self._get_selected_po()
        text = (
            self._po_formatter.format_po_text(draft, self.currency_symbol)
            if draft is not None
            else "Select a supplier PO draft to preview the formatted slip."
        )
        self.po_preview.configure(state="normal")
        self.po_preview.delete("1.0", "end")
        self.po_preview.insert("1.0", text)
        self.po_preview.configure(state="disabled")

    def _handle_export_po_csv(self) -> None:
        draft = self._get_selected_po()
        if draft is None:
            messagebox.showinfo("No PO Selected", "Select a supplier Purchase Order draft first.")
            return
        self._on_export_po_csv(draft)

    def _handle_export_po_txt(self) -> None:
        draft = self._get_selected_po()
        if draft is None:
            messagebox.showinfo("No PO Selected", "Select a supplier Purchase Order draft first.")
            return
        self._on_export_po_txt(draft)

    # ------------------------------------------------------------------
    # Tab 3: Stock Movement Audit Log
    # ------------------------------------------------------------------
    def _build_tab_movements(self) -> None:
        tab = tk.Frame(self, bg=styles.BG_CANVAS, padx=8, pady=8)
        self.add(tab, text="📒 Stock Movement Audit Log")

        bar = tk.Frame(tab, bg=styles.BG_PANEL, highlightthickness=1, highlightbackground=styles.BORDER_COLOR, padx=10, pady=6)
        bar.pack(fill="x", pady=(0, 6))

        tk.Label(bar, text="Filter Type:", bg=styles.BG_PANEL, fg=styles.TEXT_MUTED, font=styles.FONT_SMALL).pack(side="left", padx=(0, 4))
        self.mov_type_var = tk.StringVar(value="ALL")
        mcb = ttk.Combobox(
            bar,
            textvariable=self.mov_type_var,
            values=["ALL"] + [m.value for m in MovementType],
            state="readonly",
            width=14,
        )
        mcb.pack(side="left", padx=(0, 12))
        mcb.bind("<<ComboboxSelected>>", lambda _e: self._render_movement_rows())

        tk.Label(bar, text="Search SKU / Ref:", bg=styles.BG_PANEL, fg=styles.TEXT_MUTED, font=styles.FONT_SMALL).pack(side="left", padx=(0, 4))
        self.mov_search_var = tk.StringVar()
        ttk.Entry(bar, textvariable=self.mov_search_var, width=24).pack(side="left")
        self.mov_search_var.trace_add("write", lambda *_a: self._render_movement_rows())

        wrap = tk.Frame(tab, bg=styles.BG_PANEL)
        wrap.pack(fill="both", expand=True)

        cols = ("id", "ts", "sku", "product", "type", "delta", "after", "cost", "ref", "notes")
        self.mov_tree = ttk.Treeview(wrap, columns=cols, show="headings")
        for cid, text, width, anchor in [
            ("id", "ID", 52, "e"),
            ("ts", "Timestamp", 150, "w"),
            ("sku", "SKU", 110, "w"),
            ("product", "Product", 210, "w"),
            ("type", "Type", 100, "center"),
            ("delta", "Delta", 68, "e"),
            ("after", "Qty After", 75, "e"),
            ("cost", "Unit Cost", 85, "e"),
            ("ref", "Reference", 105, "w"),
            ("notes", "Notes", 220, "w"),
        ]:
            self.mov_tree.heading(cid, text=text)
            self.mov_tree.column(cid, width=width, anchor=anchor)

        self.mov_tree.tag_configure("in", foreground=styles.ACCENT_TEAL)
        self.mov_tree.tag_configure("out", foreground=styles.ACCENT_AMBER)
        self.mov_tree.tag_configure("dmg", foreground=styles.ACCENT_CRIMSON)
        _attach_scrollbars(wrap, self.mov_tree)

    # ------------------------------------------------------------------
    # Tab 4: Suppliers Directory
    # ------------------------------------------------------------------
    def _build_tab_suppliers(self) -> None:
        tab = tk.Frame(self, bg=styles.BG_CANVAS, padx=8, pady=8)
        self.add(tab, text="🚚 Suppliers Directory")

        bar = tk.Frame(tab, bg=styles.BG_PANEL, highlightthickness=1, highlightbackground=styles.BORDER_COLOR, padx=10, pady=8)
        bar.pack(fill="x", pady=(0, 6))

        self._sup_vars: dict[str, tk.StringVar] = {}
        for label, key, width, default in [
            ("Name", "sup_name", 18, ""),
            ("Contact", "sup_contact", 14, ""),
            ("Email", "sup_email", 20, ""),
            ("Phone", "sup_phone", 14, ""),
            ("Lead Days", "sup_lead", 5, "5"),
        ]:
            tk.Label(bar, text=f"{label}:", bg=styles.BG_PANEL, fg=styles.TEXT_MUTED, font=styles.FONT_SMALL).pack(side="left", padx=(0, 3))
            v = tk.StringVar(value=default)
            self._sup_vars[key] = v
            ttk.Entry(bar, textvariable=v, width=width).pack(side="left", padx=(0, 8))

        ttk.Button(bar, text="+ Add Supplier", style="Primary.TButton", command=self._handle_add_supplier).pack(side="left", padx=(0, 8))
        ttk.Button(bar, text="🗑️ Delete Selected Supplier", style="Danger.TButton", command=self._handle_delete_supplier).pack(side="right")

        wrap = tk.Frame(tab, bg=styles.BG_PANEL)
        wrap.pack(fill="both", expand=True)

        cols = ("id", "name", "contact", "email", "phone", "lead", "notes")
        self.sup_tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for cid, text, width, anchor in [
            ("id", "ID", 50, "e"),
            ("name", "Supplier Name", 220, "w"),
            ("contact", "Contact Person", 150, "w"),
            ("email", "Email", 220, "w"),
            ("phone", "Phone", 130, "w"),
            ("lead", "Lead Time (Days)", 115, "center"),
            ("notes", "Notes", 260, "w"),
        ]:
            self.sup_tree.heading(cid, text=text)
            self.sup_tree.column(cid, width=width, anchor=anchor)
        _attach_scrollbars(wrap, self.sup_tree)

    def _handle_add_supplier(self) -> None:
        try:
            name = self._sup_vars["sup_name"].get().strip()
            contact = self._sup_vars["sup_contact"].get().strip()
            email = self._sup_vars["sup_email"].get().strip()
            phone = self._sup_vars["sup_phone"].get().strip()
            lead = int(self._sup_vars["sup_lead"].get().strip())
        except ValueError:
            messagebox.showerror("Invalid Input", "Lead Days must be a whole number.")
            return
        self._on_add_supplier(Supplier(None, name, contact, email, phone, lead))
        for k in ("sup_name", "sup_contact", "sup_email", "sup_phone"):
            self._sup_vars[k].set("")
        self._sup_vars["sup_lead"].set("5")

    def _handle_delete_supplier(self) -> None:
        sel = self.sup_tree.selection()
        if not sel:
            messagebox.showinfo("No Selection", "Select a supplier to delete.")
            return
        try:
            sup_id = int(sel[0])
        except ValueError:
            return
        self._on_delete_supplier(sup_id)

    # ------------------------------------------------------------------
    # Tab 5: Valuation & Runout Forecast
    # ------------------------------------------------------------------
    def _build_tab_forecast(self) -> None:
        tab = tk.Frame(self, bg=styles.BG_CANVAS, padx=8, pady=8)
        self.add(tab, text="📈 Valuation & Runout Forecast")

        self.cat_val_label = tk.Label(
            tab,
            text="Category Wholesale Valuation: —",
            bg=styles.BG_PANEL,
            fg=styles.ACCENT_SKY,
            font=styles.FONT_MONO_BODY,
            anchor="w",
            padx=10,
            pady=8,
            highlightthickness=1,
            highlightbackground=styles.BORDER_COLOR,
        )
        self.cat_val_label.pack(fill="x", pady=(0, 6))

        wrap = tk.Frame(tab, bg=styles.BG_PANEL)
        wrap.pack(fill="both", expand=True)

        cols = ("sku", "product", "qty", "velocity", "days_left", "lead_time", "risk")
        self.forecast_tree = ttk.Treeview(wrap, columns=cols, show="headings")
        for cid, text, width, anchor in [
            ("sku", "SKU", 115, "w"),
            ("product", "Product", 260, "w"),
            ("qty", "Qty On Hand", 95, "e"),
            ("velocity", "30d Daily Velocity", 130, "e"),
            ("days_left", "Est. Days Left", 115, "e"),
            ("lead_time", "Supplier Lead Time", 130, "center"),
            ("risk", "Risk Status", 180, "center"),
        ]:
            self.forecast_tree.heading(cid, text=text)
            self.forecast_tree.column(cid, width=width, anchor=anchor)

        self.forecast_tree.tag_configure("out", background=styles.ROW_OUT_BG, foreground=styles.ACCENT_CRIMSON)
        self.forecast_tree.tag_configure("risk", background=styles.ROW_LOW_BG, foreground=styles.ACCENT_AMBER)
        self.forecast_tree.tag_configure("safe", background=styles.ROW_EVEN_BG, foreground=styles.ACCENT_TEAL)
        self.forecast_tree.tag_configure("idle", background=styles.ROW_ODD_BG, foreground=styles.TEXT_MUTED)
        _attach_scrollbars(wrap, self.forecast_tree)

    # ------------------------------------------------------------------
    # Data Refresh Methods
    # ------------------------------------------------------------------
    def refresh_all_tabs(
        self,
        products: list[ProductItem],
        alerts: list[AlertEvent],
        drafts: list[PurchaseOrderDraft],
        movements: list[StockMovement],
        suppliers: list[Supplier],
        forecasts: list[RunoutForecast],
        summary: InventorySummary,
    ) -> None:
        self._all_products = products
        self._all_movements = movements
        self._all_suppliers = suppliers
        self._po_drafts = drafts

        # Update SKU and Supplier comboboxes
        self.qa_sku_combo.configure(values=[p.sku for p in products])
        self._supplier_name_to_id = {
            s.name: s.supplier_id for s in suppliers if s.supplier_id is not None
        }
        sup_names = ["(None)"] + [s.name for s in suppliers]
        self.add_supplier_combo.configure(values=sup_names)
        if self.add_supplier_var.get() not in sup_names:
            self.add_supplier_var.set("(None)")

        self._render_catalog_rows()
        self._render_alerts(alerts)
        self._render_po_drafts(drafts)
        self._render_movement_rows()
        self._render_suppliers(suppliers)
        self._render_forecasts(forecasts, summary)

    def _render_catalog_rows(self) -> None:
        self.catalog_tree.delete(*self.catalog_tree.get_children())
        query = self.cat_search_var.get().strip().lower()
        status_filter = self.cat_status_var.get()

        for p in self._all_products:
            if status_filter != "All" and p.status.value != status_filter:
                continue
            if query and query not in p.sku.lower() and query not in p.name.lower() and query not in p.category.lower():
                continue

            tag = (
                "out"
                if p.status == StockStatus.OUT_OF_STOCK
                else ("low" if p.status == StockStatus.LOW_STOCK else "healthy")
            )
            self.catalog_tree.insert(
                "",
                "end",
                iid=str(p.product_id),
                tags=(tag,),
                values=(
                    p.sku,
                    p.name,
                    p.category,
                    p.status.value,
                    p.qty_on_hand,
                    p.reorder_point,
                    p.target_stock,
                    format_money(p.unit_cost, self.currency_symbol),
                    format_money(p.sell_price, self.currency_symbol),
                    format_money(p.wholesale_value, self.currency_symbol),
                    p.supplier_name or "—",
                ),
            )

    def _render_alerts(self, alerts: list[AlertEvent]) -> None:
        self.alerts_tree.delete(*self.alerts_tree.get_children())
        for ev in alerts:
            if ev.acknowledged:
                tag = "ack"
                st_label = "Acknowledged"
            elif ev.severity == StockStatus.OUT_OF_STOCK:
                tag = "out"
                st_label = "Active"
            else:
                tag = "low"
                st_label = "Active"
            self.alerts_tree.insert(
                "",
                "end",
                iid=str(ev.alert_id),
                tags=(tag,),
                values=(
                    ev.severity.value,
                    ev.sku,
                    ev.product_name,
                    ev.qty_on_hand,
                    ev.reorder_point,
                    ev.message,
                    st_label,
                ),
            )

    def _render_po_drafts(self, drafts: list[PurchaseOrderDraft]) -> None:
        self.po_tree.delete(*self.po_tree.get_children())
        for idx, d in enumerate(drafts):
            self.po_tree.insert(
                "",
                "end",
                iid=str(idx),
                values=(
                    d.supplier_name,
                    d.supplier_email or "—",
                    f"{d.lead_time_days}d",
                    len(d.lines),
                    d.total_units,
                    format_money(d.total_cost, self.currency_symbol),
                ),
            )
        if drafts:
            self.po_tree.selection_set("0")
            self._on_po_select(None)  # type: ignore[arg-type]
        else:
            self.po_preview.configure(state="normal")
            self.po_preview.delete("1.0", "end")
            self.po_preview.insert("1.0", "All SKUs are healthy — no restock Purchase Orders needed.")
            self.po_preview.configure(state="disabled")

    def _render_movement_rows(self) -> None:
        self.mov_tree.delete(*self.mov_tree.get_children())
        mfilter = self.mov_type_var.get()
        query = self.mov_search_var.get().strip().lower()

        for m in self._all_movements:
            if mfilter != "ALL" and m.movement_type.value != mfilter:
                continue
            if query and query not in m.sku.lower() and query not in m.reference.lower() and query not in m.product_name.lower():
                continue

            tag = (
                "in"
                if m.movement_type in (MovementType.STOCK_IN, MovementType.RETURN)
                else ("dmg" if m.movement_type == MovementType.DAMAGED else "out")
            )
            delta_str = f"+{m.qty_delta}" if m.qty_delta > 0 else str(m.qty_delta)
            self.mov_tree.insert(
                "",
                "end",
                tags=(tag,),
                values=(
                    m.movement_id,
                    m.created_at,
                    m.sku,
                    m.product_name,
                    m.movement_type.value,
                    delta_str,
                    m.qty_after,
                    format_money(m.unit_cost, self.currency_symbol),
                    m.reference or "—",
                    m.notes or "—",
                ),
            )

    def _render_suppliers(self, suppliers: list[Supplier]) -> None:
        self.sup_tree.delete(*self.sup_tree.get_children())
        for s in suppliers:
            self.sup_tree.insert(
                "",
                "end",
                iid=str(s.supplier_id),
                values=(
                    s.supplier_id,
                    s.name,
                    s.contact_name or "—",
                    s.email or "—",
                    s.phone or "—",
                    f"{s.lead_time_days} days",
                    s.notes or "—",
                ),
            )

    def _render_forecasts(
        self, forecasts: list[RunoutForecast], summary: InventorySummary
    ) -> None:
        cat_parts = [
            f"{cat}: {format_money(val, self.currency_symbol)}"
            for cat, val in summary.category_valuations.items()
        ]
        gross_str = format_money(summary.potential_gross_margin, self.currency_symbol)
        cat_text = (
            f"Category Wholesale Valuation  |  {'  •  '.join(cat_parts)}  |  Potential Gross Margin: {gross_str}"
            if cat_parts
            else "Category Wholesale Valuation: No active SKUs"
        )
        self.cat_val_label.configure(text=cat_text)

        self.forecast_tree.delete(*self.forecast_tree.get_children())
        for f in forecasts:
            if f.qty_on_hand <= 0:
                tag = "out"
                risk_txt = "OUT OF STOCK"
                days_txt = "0.0 days"
            elif f.days_until_stockout is None:
                tag = "idle"
                risk_txt = "No recent outflow"
                days_txt = "—"
            elif f.lead_time_at_risk:
                tag = "risk"
                risk_txt = f"AT RISK (<= {f.supplier_lead_time_days}d lead)"
                days_txt = f"{f.days_until_stockout} days"
            else:
                tag = "safe"
                risk_txt = "Safe buffer"
                days_txt = f"{f.days_until_stockout} days"

            self.forecast_tree.insert(
                "",
                "end",
                tags=(tag,),
                values=(
                    f.sku,
                    f.product_name,
                    f.qty_on_hand,
                    f"{f.avg_daily_outflow}/day",
                    days_txt,
                    f"{f.supplier_lead_time_days} days",
                    risk_txt,
                ),
            )
