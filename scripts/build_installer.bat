@echo off
setlocal
cd /d "%~dp0\.."

echo [STEP 1] Building standalone executable via scripts\build_exe.bat...
call "scripts\build_exe.bat"
if errorlevel 1 (
    echo [ERROR] Executable build failed. Aborting installer build.
    exit /b 1
)

echo [STEP 2] Locating Inno Setup 6 compiler (ISCC.exe)...
set "ISCC_PATH="

if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" (
    set "ISCC_PATH=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
) else if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" (
    set "ISCC_PATH=%ProgramFiles%\Inno Setup 6\ISCC.exe"
) else if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" (
    set "ISCC_PATH=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
) else (
    for %%I in (ISCC.exe) do (
        if not "%%~$PATH:I"=="" set "ISCC_PATH=%%~$PATH:I"
    )
)

if not defined ISCC_PATH (
    echo.
    echo [NOTICE] Inno Setup 6 ^(ISCC.exe^) was not found on this machine.
    echo [NOTICE] Your standalone Windows executable is already built and ready at:
    echo          dist\SmallBusinessInventoryAlerts.exe
    echo [NOTICE] To compile the Windows Setup Installer, install Inno Setup 6 from:
    echo          https://jrsoftware.org/isdl.php
    echo          and re-run scripts\build_installer.bat.
    endlocal
    exit /b 0
)

echo [INFO] Found ISCC.exe at: "%ISCC_PATH%"
"%ISCC_PATH%" "installer\setup.iss"
if errorlevel 1 (
    echo [ERROR] Inno Setup compilation failed.
    endlocal
    exit /b 1
)

echo [SUCCESS] Built Windows installer: dist_installer\SmallBusinessInventoryAlerts_Setup.exe
endlocal
exit /b 0
