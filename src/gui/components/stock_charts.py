"""Pure-Tkinter tk.Canvas Stock Health Breakdown and Top Restock Urgency charts."""

from __future__ import annotations

import tkinter as tk

from src.gui import styles
from src.models.inventory_models import InventorySummary, ProductItem, StockStatus


class StockChartsPanel(tk.Frame):
    """Side-by-side dual responsive tk.Canvas charts for stock health and restock urgency."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, bg=styles.BG_CANVAS)
        self.columnconfigure(0, weight=1, uniform="charts")
        self.columnconfigure(1, weight=1, uniform="charts")
        self.rowconfigure(0, weight=1)

        self._summary: InventorySummary | None = None
        self._products: list[ProductItem] = []

        # Left Card: Stock Health Breakdown
        left_card = tk.Frame(
            self,
            bg=styles.BG_PANEL,
            highlightthickness=1,
            highlightbackground=styles.BORDER_COLOR,
            padx=12,
            pady=8,
        )
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        tk.Label(
            left_card,
            text="📦 Stock Health Breakdown",
            bg=styles.BG_PANEL,
            fg=styles.TEXT_PRIMARY,
            font=styles.FONT_SUBTITLE,
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        self.health_canvas = tk.Canvas(
            left_card,
            bg=styles.BG_PANEL,
            highlightthickness=0,
            height=138,
        )
        self.health_canvas.pack(fill="both", expand=True)
        self.health_canvas.bind("<Configure>", lambda _e: self._draw_health_chart())

        # Right Card: Top Restock Urgency
        right_card = tk.Frame(
            self,
            bg=styles.BG_PANEL,
            highlightthickness=1,
            highlightbackground=styles.BORDER_COLOR,
            padx=12,
            pady=8,
        )
        right_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        tk.Label(
            right_card,
            text="🚨 Top Restock Urgency (Qty vs. Reorder Point)",
            bg=styles.BG_PANEL,
            fg=styles.TEXT_PRIMARY,
            font=styles.FONT_SUBTITLE,
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        self.urgency_canvas = tk.Canvas(
            right_card,
            bg=styles.BG_PANEL,
            highlightthickness=0,
            height=138,
        )
        self.urgency_canvas.pack(fill="both", expand=True)
        self.urgency_canvas.bind("<Configure>", lambda _e: self._draw_urgency_chart())

    def update_charts(
        self, summary: InventorySummary, products: list[ProductItem]
    ) -> None:
        """Update chart data and redraw both canvases."""
        self._summary = summary
        self._products = list(products)
        self._draw_health_chart()
        self._draw_urgency_chart()

    def _draw_health_chart(self) -> None:
        c = self.health_canvas
        c.delete("all")
        w = max(c.winfo_width(), 280)
        h = max(c.winfo_height(), 120)

        if self._summary is None or self._summary.total_skus <= 0:
            c.create_text(
                w // 2,
                h // 2,
                text="No active SKUs yet. Add a SKU or click 'Seed Demo Store'.",
                fill=styles.TEXT_MUTED,
                font=styles.FONT_BODY,
            )
            return

        total = self._summary.total_skus
        healthy = self._summary.healthy_count
        low = self._summary.low_stock_count
        out = self._summary.out_of_stock_count

        pad_x = 12
        bar_x0 = pad_x
        bar_x1 = w - pad_x
        bar_w = max(bar_x1 - bar_x0, 40)
        bar_y0 = 20
        bar_y1 = 52

        # Background track
        c.create_rectangle(
            bar_x0,
            bar_y0,
            bar_x1,
            bar_y1,
            fill=styles.BG_INPUT,
            outline=styles.BORDER_COLOR,
            width=1,
        )

        segments = [
            ("Healthy", healthy, styles.ACCENT_TEAL),
            ("Low Stock", low, styles.ACCENT_AMBER),
            ("Out of Stock", out, styles.ACCENT_CRIMSON),
        ]

        cursor = float(bar_x0)
        for idx, (_label, count, color) in enumerate(segments):
            if count <= 0:
                continue
            seg_w = (count / total) * bar_w
            x_end = bar_x1 if idx == 2 or cursor + seg_w > bar_x1 else cursor + seg_w
            c.create_rectangle(
                cursor,
                bar_y0,
                x_end,
                bar_y1,
                fill=color,
                outline="",
            )
            if (x_end - cursor) >= 34:
                pct = int(round((count / total) * 100))
                c.create_text(
                    (cursor + x_end) / 2,
                    (bar_y0 + bar_y1) / 2,
                    text=f"{pct}%",
                    fill="#121110" if color != styles.ACCENT_CRIMSON else styles.TEXT_PRIMARY,
                    font=styles.FONT_MONO_BOLD,
                )
            cursor = x_end

        # Legend row below stacked bar
        legend_y = 78
        col_w = bar_w / 3
        for idx, (label, count, color) in enumerate(segments):
            lx = bar_x0 + idx * col_w
            pct = (count / total) * 100.0
            c.create_rectangle(
                lx, legend_y - 6, lx + 12, legend_y + 6, fill=color, outline=""
            )
            c.create_text(
                lx + 18,
                legend_y,
                text=f"{label}",
                fill=styles.TEXT_PRIMARY,
                font=(styles.FONT_FAMILY, 9, "bold"),
                anchor="w",
            )
            c.create_text(
                lx + 18,
                legend_y + 18,
                text=f"{count} SKUs ({pct:.1f}%)",
                fill=styles.TEXT_MUTED,
                font=styles.FONT_MONO_BODY,
                anchor="w",
            )

    def _draw_urgency_chart(self) -> None:
        c = self.urgency_canvas
        c.delete("all")
        w = max(c.winfo_width(), 320)
        h = max(c.winfo_height(), 120)

        if not self._products:
            c.create_text(
                w // 2,
                h // 2,
                text="No SKU stock data to chart.",
                fill=styles.TEXT_MUTED,
                font=styles.FONT_BODY,
            )
            return

        # Rank by urgency ratio: qty_on_hand / max(reorder_point, 1)
        ranked = sorted(
            self._products,
            key=lambda p: (
                0 if p.status == StockStatus.OUT_OF_STOCK else (1 if p.status == StockStatus.LOW_STOCK else 2),
                p.qty_on_hand / max(p.reorder_point, 1),
                p.qty_on_hand,
                p.sku,
            ),
        )[:6]

        label_w = 104
        right_pad = 64
        chart_x0 = label_w
        chart_x1 = max(w - right_pad, chart_x0 + 80)
        chart_w = chart_x1 - chart_x0

        max_val = max(
            max((max(p.qty_on_hand, p.reorder_point) for p in ranked), default=1),
            1,
        )

        row_count = len(ranked)
        top_pad = 6
        avail_h = max(h - top_pad - 6, row_count * 18)
        row_h = avail_h / row_count
        bar_h = min(13, max(8, row_h - 8))

        for idx, item in enumerate(ranked):
            cy = top_pad + idx * row_h + row_h / 2
            y0 = cy - bar_h / 2
            y1 = cy + bar_h / 2

            # SKU label
            sku_disp = item.sku if len(item.sku) <= 13 else item.sku[:12] + "…"
            c.create_text(
                6,
                cy,
                text=sku_disp,
                fill=styles.TEXT_PRIMARY,
                font=styles.FONT_MONO_BODY,
                anchor="w",
            )

            # Track background
            c.create_rectangle(
                chart_x0,
                y0,
                chart_x1,
                y1,
                fill=styles.BG_INPUT,
                outline="",
            )

            # Quantity bar
            bar_color = (
                styles.ACCENT_CRIMSON
                if item.status == StockStatus.OUT_OF_STOCK
                else (
                    styles.ACCENT_AMBER
                    if item.status == StockStatus.LOW_STOCK
                    else styles.ACCENT_TEAL
                )
            )
            qty_w = (item.qty_on_hand / max_val) * chart_w
            if item.qty_on_hand > 0:
                c.create_rectangle(
                    chart_x0,
                    y0,
                    chart_x0 + max(qty_w, 3),
                    y1,
                    fill=bar_color,
                    outline="",
                )
            else:
                # Subtle crimson outline marker at 0 so stockout is unmistakable
                c.create_rectangle(
                    chart_x0,
                    y0,
                    chart_x0 + 3,
                    y1,
                    fill=styles.ACCENT_CRIMSON,
                    outline="",
                )

            # Dashed reorder_point threshold marker line
            rp_x = chart_x0 + (item.reorder_point / max_val) * chart_w
            marker_color = (
                styles.ACCENT_CRIMSON
                if item.status == StockStatus.OUT_OF_STOCK
                else styles.ACCENT_AMBER
            )
            c.create_line(
                rp_x,
                y0 - 3,
                rp_x,
                y1 + 3,
                fill=marker_color,
                width=2,
                dash=(3, 2),
            )

            # Qty / Reorder readout
            c.create_text(
                chart_x1 + 6,
                cy,
                text=f"{item.qty_on_hand}/{item.reorder_point}",
                fill=bar_color,
                font=styles.FONT_MONO_BOLD,
                anchor="w",
            )
