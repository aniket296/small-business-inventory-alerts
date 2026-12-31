<div align="center">

# 📦 Small Business Inventory & Stock Threshold Alert System

**Offline, ACID-Backed Windows 10/11 Desktop Inventory Studio, Threshold Monitor & Auto-Restock PO Generator**

![Windows 10/11](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=for-the-badge&logo=windows&logoColor=white)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![ACID SQLite Vault](https://img.shields.io/badge/Storage-ACID%20SQLite%20WAL-14B8A6?style=for-the-badge&logo=sqlite&logoColor=white)
![Native Audio/Visual Alerts](https://img.shields.io/badge/Alerts-Winsound%20%2B%20Visual%20Banners-F59E0B?style=for-the-badge)
![Auto-Restock POs](https://img.shields.io/badge/Workflow-Auto--Restock%20POs-38BDF8?style=for-the-badge)
![Exact Decimal Valuation](https://img.shields.io/badge/Math-Exact%20Decimal%20Currency-14B8A6?style=for-the-badge)
![Zero Cloud Fees](https://img.shields.io/badge/Pricing-100%25%20Offline%20%26%20Zero%20SaaS%20Fees-F43F5E?style=for-the-badge)
![Packaging](https://img.shields.io/badge/Dist-PyInstaller%20%2B%20Inno%20Setup-A8A29E?style=for-the-badge)
![License MIT](https://img.shields.io/badge/License-MIT-FAF7F2?style=for-the-badge)

</div>

---

## 🎯 Why This Exists (Real-World Impact)

Independent retailers, hardware shops, specialty coffee bars, and local workshops lose sales every week to silent stockouts—or overpay for bloated cloud inventory subscriptions just to track a few hundred SKUs at the counter.

**Small Business Inventory & Stock Threshold Alert System** replaces fragile spreadsheets and monthly SaaS fees with a fast, **100% offline Windows desktop studio** backed by an **ACID SQLite WAL database**. Staff can record counter stock-ins, sales outflows, returns, and damaged goods in seconds, receive immediate **audible (`winsound`) and visual threshold alerts** before shelves run empty, forecast **Days Until Stockout** against supplier lead times, and export supplier-grouped **Auto-Restock Purchase Orders (`.csv` & `.txt`)** with one click.

---

## ✨ Key Features

- **🔒 ACID SQLite Inventory Vault & Atomic Movement Ledger (`inventory_db.py`, `inventory_engine.py`)**
  - Uses SQLite `WAL` journal mode with `PRAGMA foreign_keys = ON` and canonical `Decimal` strings (`TEXT`) for **zero IEEE-754 floating-point drift**.
  - Every stock change (`STOCK_IN`, `STOCK_OUT`, `ADJUSTMENT`, `RETURN`, `DAMAGED`) updates `qty_on_hand` and appends an immutable audit ledger row inside a single atomic transaction while strictly **blocking negative-stock outflows**.
- **🔔 Real-Time Threshold Monitor & Native Windows Audio Alerter (`threshold_alert_engine.py`)**
  - Continuously classifies every active SKU as `Healthy`, `Low Stock`, or `Out of Stock` against its `reorder_point`.
  - Triggers native Windows `winsound.Beep` chimes (distinct patterns for Low Stock vs. Out of Stock) with configurable cooldown throttling, Mute toggle, graceful silent fallback, and persistent top-of-window visual alert banners.
- **📈 30-Day Sales Velocity & Days-Until-Stockout Forecaster**
  - Computes trailing 30-day average daily outflow per SKU to project **Days Until Stockout** and automatically flags **Lead-Time Risk** whenever projected runout is shorter than the linked supplier's `lead_time_days`.
- **🚚 Supplier Directory & Auto-Restock Purchase Order Engine (`purchase_order_engine.py`)**
  - Links SKUs to preferred vendors (contact person, email, phone, lead time in days) and groups all `LOW_STOCK` and `OUT_OF_STOCK` items by supplier into structured `PurchaseOrderDraft` objects—calculating target restock quantities and exact `Decimal` wholesale order totals ready to export as **`.csv`** or email-ready **`.txt`** PO slips.
- **📊 Live Pure-Tkinter Stock Health & Restock Urgency Charts (`stock_charts.py`)**
  - Responsive `tk.Canvas` **Stock Health Breakdown** stacked bar and **Top Restock Urgency (Qty vs. Reorder Point)** horizontal bar chart with dashed reorder threshold markers—styled in the bespoke **Deep Espresso-Charcoal & Industrial Amber-Teal** theme.
- **📂 Bulk SKU CSV Importer, Forensic Exporters & Demo Store Seeder (`report_exporter.py`, `demo_seeder.py`)**
  - Import existing product spreadsheets (`SKU, Name, Category, Qty, Reorder_Point, Target_Stock, Unit_Cost, Sell_Price, Supplier`) with automatic supplier creation and currency-symbol cleanup.
  - Export **Inventory Valuation CSV**, **Stock Movement Audit CSV**, **Supplier Purchase Orders (CSV/TXT)**, and **Full Inventory Snapshot JSON**.
  - Launch with a one-click **✨ Seed Demo Store** (4 suppliers, 18 SKUs, 25-day sales velocity history, 4 low-stock & 2 out-of-stock SKUs) to explore every chart, alert, and PO workflow immediately.

---

## 🏗️ Visual Architecture & Directory Tree

```text
small-business-inventory-alerts/
├── .env.example                          # Isolated runtime & alert cooldown defaults
├── pyproject.toml                        # Project metadata, runtime & dev dependencies
├── requirements.txt                      # Minimal runtime deps (Pillow, python-dotenv)
├── run_local.bat                         # One-click local virtual-env launcher
├── build_windows.spec                    # PyInstaller standalone .exe specification
├── assets/
│   └── app_icon.ico                      # Multi-res Espresso/Teal/Amber crate & bell icon
├── installer/
│   └── setup.iss                         # Inno Setup 6 Windows installer definition
├── scripts/
│   ├── generate_icon.py                  # Programmatic Pillow multi-res .ico generator
│   ├── build_exe.bat                     # Automated pytest -> icon -> PyInstaller pipeline
│   └── build_installer.bat               # Automated .exe -> Inno Setup pipeline (with fallback)
├── src/
│   ├── main.py                           # High-DPI Windows entrypoint
│   ├── models/
│   │   └── inventory_models.py           # Decimal-backed dataclasses & status enums
│   ├── utils/
│   │   ├── config.py                     # .env loader, ~/.local_inventory_alerts/ paths, money fmt
│   │   └── logger.py                     # Rotating file logger & GUI status queue handler
│   ├── core/
│   │   ├── inventory_db.py               # ACID SQLite WAL vault & atomic movement SQL
│   │   ├── inventory_engine.py           # Validation, negative-stock guard & summary math
│   │   ├── threshold_alert_engine.py     # Threshold scan, 30d runout forecast & winsound chime
│   │   ├── purchase_order_engine.py      # Supplier-grouped PO drafts & plain-text PO slips
│   │   ├── demo_seeder.py                # 18-SKU retail store seeder w/ 25d sales history
│   │   └── report_exporter.py            # Bulk CSV importer & CSV/TXT/JSON forensic exporters
│   └── gui/
│       ├── styles.py                     # Deep Espresso-Charcoal & Industrial Amber-Teal theme
│       ├── app.py                        # Root studio controller, alert banner & monitor loop
│       └── components/
│           ├── toolbar.py                # Top monitoring, audio mute, demo & export controls
│           ├── kpi_strip.py              # 5-card retail KPI strip
│           ├── stock_charts.py           # Pure-Tkinter Stock Health & Restock Urgency charts
│           └── inventory_tabs.py         # 5-tab catalog, alerts/POs, audit, suppliers & forecast
└── tests/
    ├── conftest.py                       # Isolated SQLite & deterministic mock clock fixtures
    ├── test_inventory_db_and_engine.py   # ACID movements, negative-stock guard & Decimal math
    ├── test_alerts_and_purchase_orders.py# Threshold deduplication, cooldown, runout & PO drafts
    └── test_exports_and_demo.py          # Demo seeder, CSV import & all CSV/TXT/JSON exports
```

---

## 🚀 Quickstart Guide (4 Options)

### Option 1: Windows Installer (End Users — Recommended)
1. Download **`SmallBusinessInventoryAlerts_Setup.exe`** from the GitHub Releases page.
2. Run the installer wizard (creates Start Menu entry, optional Desktop shortcut, and Control Panel uninstaller).
3. Launch **Small Business Inventory & Stock Threshold Alert System** and click **`✨ Seed Demo Store`** to test alerts and Purchase Orders immediately.

### Option 2: One-Click Local Source Launcher (`run_local.bat`)
1. Clone this repository:
   ```bat
   git clone https://github.com/aniket296/small-business-inventory-alerts.git
   cd small-business-inventory-alerts
   ```
2. Double-click **`run_local.bat`** (or run it in Command Prompt). It automatically creates `.venv`, installs `requirements.txt`, generates `assets\app_icon.ico` if needed, and launches the desktop studio.

### Option 3: Developer Terminal Setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python scripts/generate_icon.py
python -m src.main
```

### Option 4: Rebuilding the Standalone `.exe` & Windows Installer
- **Standalone Portable Executable (`dist\SmallBusinessInventoryAlerts.exe`):**
  ```bat
  scripts\build_exe.bat
  ```
- **Windows Setup Installer (`dist_installer\SmallBusinessInventoryAlerts_Setup.exe`):**
  ```bat
  scripts\build_installer.bat
  ```
  *(Automatically runs tests, builds the `.exe`, and compiles `installer\setup.iss` if Inno Setup 6 is installed; exits cleanly with a notice if Inno Setup is not present.)*

---

## 🛠️ Tech Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Runtime** | Python 3.11+ | Core application logic & standard library |
| **Database** | SQLite 3 (`WAL` + `FK`) | 100% offline ACID local inventory vault (`~/.local_inventory_alerts/inventory.db`) |
| **Financial Math** | `decimal.Decimal` | Canonical string-stored currency & valuations with zero float drift |
| **Desktop GUI** | Tkinter / `ttk` (`clam`) | High-DPI Windows 10/11 studio & pure-Canvas live stock charts |
| **Audio Alerts** | Native `winsound` | Severity-specific low-stock & stockout chimes with cooldown & mute |
| **Imaging & Config** | `Pillow`, `python-dotenv` | Programmatic multi-resolution `.ico` generation & `.env` configuration |
| **Testing & Packaging** | `pytest`, `PyInstaller`, `Inno Setup 6` | Automated unit test suite, standalone `.exe`, and Windows Setup wizard |

---

## 🧪 Running the Automated Test Suite

```powershell
.\.venv\Scripts\pytest.exe -v
```

All tests run against isolated temporary SQLite databases and deterministic clocks—leaving your local `~/.local_inventory_alerts/` vault untouched.
