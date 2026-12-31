"""Deep Espresso-Charcoal & Industrial Amber-Teal theme configuration for Tkinter/TTK."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

# Studio Palette
BG_CANVAS = "#121110"        # Deep Espresso-Charcoal Canvas
BG_PANEL = "#1C1A18"         # Elevated Panel / Card Surface
BG_INPUT = "#24211E"         # Input / Field Recessed Surface
BG_HOVER = "#2A2622"         # Subtle Hover / Active Surface
BORDER_COLOR = "#302C28"     # Structural Border / Divider

ACCENT_TEAL = "#14B8A6"      # Primary Brand / Healthy Stock / Stock-In
ACCENT_TEAL_DARK = "#0F766E" # Pressed Primary Teal
ACCENT_AMBER = "#F59E0B"     # Secondary / Low-Stock / Lead-Time Risk / Pending POs
ACCENT_SKY = "#38BDF8"       # Tertiary / Supplier Metadata & Valuation Info
ACCENT_CRIMSON = "#F43F5E"   # Critical / Out-of-Stock & Negative-Stock Blocks

TEXT_PRIMARY = "#FAF7F2"     # Warm Cream
TEXT_MUTED = "#A8A29E"       # Muted Stone

# Row Tint Backgrounds (Subtle dark blends for readability in Treeviews)
ROW_LOW_BG = "#2D2312"
ROW_OUT_BG = "#33161D"
ROW_EVEN_BG = "#1C1A18"
ROW_ODD_BG = "#171513"

# Fonts
FONT_FAMILY = "Segoe UI"
FONT_MONO = "Consolas"

FONT_TITLE = (FONT_FAMILY, 13, "bold")
FONT_SUBTITLE = (FONT_FAMILY, 10, "bold")
FONT_BODY = (FONT_FAMILY, 9)
FONT_SMALL = (FONT_FAMILY, 8)
FONT_KPI_VALUE = (FONT_MONO, 16, "bold")
FONT_KPI_LABEL = (FONT_FAMILY, 8, "bold")
FONT_MONO_BODY = (FONT_MONO, 9)
FONT_MONO_BOLD = (FONT_MONO, 9, "bold")


def apply_studio_theme(root: tk.Tk) -> ttk.Style:
    """Configure ttk.Style('clam') with the Deep Espresso-Charcoal & Industrial Amber-Teal palette."""
    root.configure(bg=BG_CANVAS)

    style = ttk.Style(root)
    style.theme_use("clam")

    # Base frames & labels
    style.configure("TFrame", background=BG_CANVAS)
    style.configure("Panel.TFrame", background=BG_PANEL)
    style.configure(
        "Card.TFrame",
        background=BG_PANEL,
        relief="solid",
        borderwidth=1,
    )

    style.configure(
        "TLabel",
        background=BG_CANVAS,
        foreground=TEXT_PRIMARY,
        font=FONT_BODY,
    )
    style.configure(
        "Panel.TLabel",
        background=BG_PANEL,
        foreground=TEXT_PRIMARY,
        font=FONT_BODY,
    )
    style.configure(
        "Muted.TLabel",
        background=BG_PANEL,
        foreground=TEXT_MUTED,
        font=FONT_SMALL,
    )
    style.configure(
        "CanvasMuted.TLabel",
        background=BG_CANVAS,
        foreground=TEXT_MUTED,
        font=FONT_SMALL,
    )
    style.configure(
        "Section.TLabel",
        background=BG_PANEL,
        foreground=TEXT_PRIMARY,
        font=FONT_SUBTITLE,
    )

    # Buttons
    style.configure(
        "TButton",
        background=BG_INPUT,
        foreground=TEXT_PRIMARY,
        bordercolor=BORDER_COLOR,
        lightcolor=BORDER_COLOR,
        darkcolor=BORDER_COLOR,
        focuscolor=ACCENT_TEAL,
        padding=(10, 5),
        font=FONT_BODY,
    )
    style.map(
        "TButton",
        background=[("active", BG_HOVER), ("pressed", BORDER_COLOR)],
        foreground=[("disabled", TEXT_MUTED)],
    )

    style.configure(
        "Primary.TButton",
        background=ACCENT_TEAL,
        foreground="#0B1110",
        bordercolor=ACCENT_TEAL,
        lightcolor=ACCENT_TEAL,
        darkcolor=ACCENT_TEAL_DARK,
        padding=(11, 5),
        font=(FONT_FAMILY, 9, "bold"),
    )
    style.map(
        "Primary.TButton",
        background=[("active", "#2DD4BF"), ("pressed", ACCENT_TEAL_DARK)],
    )

    style.configure(
        "Amber.TButton",
        background=ACCENT_AMBER,
        foreground="#121110",
        bordercolor=ACCENT_AMBER,
        padding=(11, 5),
        font=(FONT_FAMILY, 9, "bold"),
    )
    style.map(
        "Amber.TButton",
        background=[("active", "#FBBF24"), ("pressed", "#D97706")],
    )

    style.configure(
        "Danger.TButton",
        background=ACCENT_CRIMSON,
        foreground=TEXT_PRIMARY,
        bordercolor=ACCENT_CRIMSON,
        padding=(10, 5),
        font=(FONT_FAMILY, 9, "bold"),
    )
    style.map(
        "Danger.TButton",
        background=[("active", "#FB7185"), ("pressed", "#E11D48")],
    )

    # Checkbutton
    style.configure(
        "TCheckbutton",
        background=BG_PANEL,
        foreground=TEXT_PRIMARY,
        indicatorcolor=BG_INPUT,
        indicatorbackground=BG_INPUT,
        font=FONT_BODY,
    )
    style.map(
        "TCheckbutton",
        background=[("active", BG_PANEL)],
        indicatorcolor=[("selected", ACCENT_AMBER)],
    )

    # Entry & Combobox
    style.configure(
        "TEntry",
        fieldbackground=BG_INPUT,
        foreground=TEXT_PRIMARY,
        insertcolor=TEXT_PRIMARY,
        bordercolor=BORDER_COLOR,
        lightcolor=BORDER_COLOR,
        darkcolor=BORDER_COLOR,
        padding=4,
        font=FONT_MONO_BODY,
    )
    style.configure(
        "TCombobox",
        fieldbackground=BG_INPUT,
        background=BG_INPUT,
        foreground=TEXT_PRIMARY,
        arrowcolor=TEXT_PRIMARY,
        bordercolor=BORDER_COLOR,
        lightcolor=BORDER_COLOR,
        darkcolor=BORDER_COLOR,
        padding=4,
        font=FONT_BODY,
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", BG_INPUT)],
        foreground=[("readonly", TEXT_PRIMARY)],
        selectbackground=[("readonly", BG_HOVER)],
        selectforeground=[("readonly", TEXT_PRIMARY)],
    )

    # Notebook
    style.configure(
        "TNotebook",
        background=BG_CANVAS,
        bordercolor=BORDER_COLOR,
        tabmargins=(2, 4, 2, 0),
    )
    style.configure(
        "TNotebook.Tab",
        background=BG_PANEL,
        foreground=TEXT_MUTED,
        bordercolor=BORDER_COLOR,
        padding=(12, 6),
        font=(FONT_FAMILY, 9, "bold"),
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", BG_HOVER), ("active", BG_INPUT)],
        foreground=[("selected", ACCENT_TEAL), ("active", TEXT_PRIMARY)],
    )

    # Treeview
    style.configure(
        "Treeview",
        background=BG_PANEL,
        foreground=TEXT_PRIMARY,
        fieldbackground=BG_PANEL,
        bordercolor=BORDER_COLOR,
        rowheight=25,
        font=FONT_MONO_BODY,
    )
    style.configure(
        "Treeview.Heading",
        background=BG_INPUT,
        foreground=TEXT_PRIMARY,
        bordercolor=BORDER_COLOR,
        relief="flat",
        font=(FONT_FAMILY, 9, "bold"),
        padding=(6, 5),
    )
    style.map(
        "Treeview.Heading",
        background=[("active", BG_HOVER)],
    )
    style.map(
        "Treeview",
        background=[("selected", "#134E4A")],
        foreground=[("selected", TEXT_PRIMARY)],
    )

    # Scrollbars
    style.configure(
        "Vertical.TScrollbar",
        background=BG_INPUT,
        troughcolor=BG_CANVAS,
        bordercolor=BORDER_COLOR,
        arrowcolor=TEXT_MUTED,
    )
    style.configure(
        "Horizontal.TScrollbar",
        background=BG_INPUT,
        troughcolor=BG_CANVAS,
        bordercolor=BORDER_COLOR,
        arrowcolor=TEXT_MUTED,
    )

    return style
