@echo off
setlocal

echo ========================================
echo   HathiTrust Downloader - optimized EXE
echo ========================================
echo.

set "VENV=.pack-venv"
set "PY=%VENV%\Scripts\python.exe"
set "OUT_NAME=HathiTrust-Downloader-v2.1.1"
set "OUT_EXE=dist\%OUT_NAME%.exe"

if not exist "%PY%" (
    echo [ERROR] Cannot find %PY%
    echo.
    echo Please create the packaging environment first:
    echo   C:\Users\HP\AppData\Local\Programs\Python\Python310\python.exe -m venv .pack-venv
    echo   .pack-venv\Scripts\python.exe -m pip install --upgrade pip
    echo   .pack-venv\Scripts\python.exe -m pip install -r requirements.lock pyinstaller==6.21.0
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

"%PY%" -m PyInstaller --noconfirm --clean --onefile --windowed --optimize 2 ^
    --name "%OUT_NAME%" ^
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
