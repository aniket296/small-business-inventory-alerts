@echo off
setlocal
cd /d "%~dp0\.."

if not exist ".venv\Scripts\activate.bat" (
    echo [ERROR] Virtual environment .venv not found. Run python -m venv .venv and install dependencies first.
    exit /b 1
)

call ".venv\Scripts\activate.bat"

echo [1/3] Running automated unit tests (pytest)...
pytest -q
if errorlevel 1 (
    echo [ERROR] Unit tests failed. Aborting executable build.
    exit /b 1
)

echo [2/3] Generating multi-resolution Windows icon...
python scripts\generate_icon.py
if errorlevel 1 (
    echo [ERROR] Icon generation failed.
    exit /b 1
)

echo [3/3] Building standalone SmallBusinessInventoryAlerts.exe with PyInstaller...
pyinstaller --clean --noconfirm build_windows.spec
if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    exit /b 1
)

if not exist "dist\SmallBusinessInventoryAlerts.exe" (
    echo [ERROR] Expected binary dist\SmallBusinessInventoryAlerts.exe was not created.
    exit /b 1
)

echo [SUCCESS] Built standalone executable: dist\SmallBusinessInventoryAlerts.exe
endlocal
exit /b 0
