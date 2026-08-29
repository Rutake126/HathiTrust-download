@echo off
setlocal

echo ========================================
echo   HathiTrust Downloader - optimized EXE
echo ========================================
echo.

set "VENV=.pack-venv"
set "PY=%VENV%\Scripts\python.exe"
set "OUT_NAME=HathiTrust-Downloader-v3.0"
set "OUT_EXE=dist\%OUT_NAME%.exe"
set "UPX_DIR=upx_bin\upx-4.2.4-win64"

if not exist "%PY%" (
    echo [ERROR] Cannot find %PY%
    echo.
    echo Please create the packaging environment first:
    echo   python -m venv .pack-venv
    echo   .pack-venv\Scripts\python.exe -m pip install --upgrade pip
    echo   .pack-venv\Scripts\python.exe -m pip install -r requirements.lock pyinstaller
    echo.
    pause
    exit /b 1
)

tasklist /FI "IMAGENAME eq %OUT_NAME%.exe" 2>NUL | find /I "%OUT_NAME%.exe" >NUL
if not errorlevel 1 (
    echo [ERROR] %OUT_NAME%.exe is currently running.
    echo.
    echo Please close the app before rebuilding, then run this script again.
    echo Target file:
    echo   %OUT_EXE%
    echo.
    pause
    exit /b 1
)

set "UPX_FLAG="
if exist "%UPX_DIR%\upx.exe" (
    set "UPX_FLAG=--upx-dir %UPX_DIR%"
)

"%PY%" -m PyInstaller --noconfirm --clean --onefile --windowed --optimize 2 ^
    %UPX_FLAG% ^
    --name "%OUT_NAME%" ^
    --icon "assets\app.ico" ^
    --add-data "web;web" ^
    --add-data "assets;assets" ^
    --hidden-import DrissionPage ^
    --hidden-import img2pdf ^
    --hidden-import webview ^
    --hidden-import pythonnet ^
    --collect-submodules webview ^
    --exclude-module pytest ^
    --exclude-module unittest ^
    --exclude-module doctest ^
    --exclude-module pydoc ^
    --exclude-module numpy ^
    --exclude-module pandas ^
    --exclude-module matplotlib ^
    --exclude-module PyQt5 ^
    --exclude-module PyQt6 ^
    --exclude-module PySide6 ^
    --exclude-module IPython ^
    --exclude-module jupyter ^
    --exclude-module notebook ^
    --exclude-module pikepdf ^
    --exclude-module PIL._avif ^
    --exclude-module PIL._imagingtk ^
    --exclude-module tkinter ^
    --exclude-module _tkinter ^
    --exclude-module sqlite3 ^
    --exclude-module _sqlite3 ^
    --exclude-module lxml.objectify ^
    --exclude-module lxml.html.diff ^
    --exclude-module multiprocessing ^
    main.py

if errorlevel 1 (
    echo.
    echo ========================================
    echo   Build failed.
    echo ========================================
    pause
    exit /b 1
)

echo.
echo ========================================
echo   Build complete:
echo   dist\%OUT_NAME%.exe
echo ========================================
pause
