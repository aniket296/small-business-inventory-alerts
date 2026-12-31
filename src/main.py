"""Application entrypoint with Windows High-DPI awareness."""

from __future__ import annotations

import ctypes
import tkinter as tk

from src.gui.app import InventoryStudioApp
from src.utils.logger import setup_logger


def enable_windows_dpi_awareness() -> None:
    """Enable per-monitor / system DPI awareness on Windows 10/11."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()  # type: ignore[attr-defined]
        except Exception:
            pass


def main() -> None:
    """Launch the Small Business Inventory & Stock Threshold Alert System desktop studio."""
    enable_windows_dpi_awareness()
    setup_logger()
    root = tk.Tk()
    InventoryStudioApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
