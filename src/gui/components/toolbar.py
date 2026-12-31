"""Top studio action bar with threshold monitoring, audio mute toggle, demo seeder, and exports."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from src.gui import styles


class StudioToolbar(tk.Frame):
    """Elevated top studio toolbar grouping monitoring, audio, demo, import, and export controls."""

    def __init__(
        self,
        parent: tk.Misc,
        on_check_alerts: Callable[[], None],
        on_toggle_mute: Callable[[bool], None],
        on_seed_demo: Callable[[], None],
        on_import_csv: Callable[[], None],
        on_export_valuation: Callable[[], None],
        on_export_movements: Callable[[], None],
        on_export_json: Callable[[], None],
        initial_muted: bool = False,
    ) -> None:
        super().__init__(
            parent,
            bg=styles.BG_PANEL,
            highlightthickness=1,
            highlightbackground=styles.BORDER_COLOR,
            padx=12,
            pady=8,
        )
        self._on_toggle_mute = on_toggle_mute
        self.muted_var = tk.BooleanVar(value=initial_muted)

        # Left Brand Title
        brand_frame = tk.Frame(self, bg=styles.BG_PANEL)
        brand_frame.pack(side="left", padx=(0, 14))
        tk.Label(
            brand_frame,
            text="INVENTORY & ALERT STUDIO",
            bg=styles.BG_PANEL,
            fg=styles.ACCENT_TEAL,
            font=(styles.FONT_FAMILY, 11, "bold"),
        ).pack(anchor="w")
        tk.Label(
            brand_frame,
            text="Offline ACID Retail Vault • Threshold Monitor",
            bg=styles.BG_PANEL,
            fg=styles.TEXT_MUTED,
            font=styles.FONT_SMALL,
        ).pack(anchor="w")

        # Monitoring & Audio Group
        mon_group = tk.Frame(self, bg=styles.BG_PANEL)
        mon_group.pack(side="left", padx=(4, 12))

        self.btn_check_alerts = ttk.Button(
            mon_group,
            text="🔔 Check Alerts Now",
            style="Amber.TButton",
            command=on_check_alerts,
        )
        self.btn_check_alerts.pack(side="left", padx=(0, 6))

        self.chk_audio = ttk.Checkbutton(
            mon_group,
            text=self._mute_label(initial_muted),
            variable=self.muted_var,
            command=self._handle_mute_change,
        )
        self.chk_audio.pack(side="left", padx=(0, 8))

        self.btn_seed_demo = ttk.Button(
            mon_group,
            text="✨ Seed Demo Store",
            style="Primary.TButton",
            command=on_seed_demo,
        )
        self.btn_seed_demo.pack(side="left", padx=(0, 4))

        # Divider
        tk.Frame(self, bg=styles.BORDER_COLOR, width=1, height=28).pack(
            side="left", padx=8, fill="y"
        )

        # Import & Exports Group
        exp_group = tk.Frame(self, bg=styles.BG_PANEL)
        exp_group.pack(side="right")

        ttk.Button(
            exp_group,
            text="📂 Import SKUs CSV...",
            command=on_import_csv,
        ).pack(side="left", padx=3)

        ttk.Button(
            exp_group,
            text="📊 Valuation CSV",
            command=on_export_valuation,
        ).pack(side="left", padx=3)

        ttk.Button(
            exp_group,
            text="📒 Movements CSV",
            command=on_export_movements,
        ).pack(side="left", padx=3)

        ttk.Button(
            exp_group,
            text="💾 Snapshot JSON",
            command=on_export_json,
        ).pack(side="left", padx=(3, 0))

    @staticmethod
    def _mute_label(muted: bool) -> str:
        return "🔇 Audio Muted" if muted else "🔊 Audio Alerts ON"

    def _handle_mute_change(self) -> None:
        is_muted = bool(self.muted_var.get())
        self.chk_audio.configure(text=self._mute_label(is_muted))
        self._on_toggle_mute(is_muted)

    def set_muted(self, muted: bool) -> None:
        self.muted_var.set(muted)
        self.chk_audio.configure(text=self._mute_label(muted))
