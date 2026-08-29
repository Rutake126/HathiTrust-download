@echo off
echo ========================================
echo   HathiTrust Downloader - 打包为 EXE
echo ========================================
echo.

E:\2025\venv\Scripts\pyinstaller.exe --noconfirm --onefile --windowed ^
    --name "HathiTrust-Downloader" ^
    --icon "assets\app.ico" ^
    --add-data "web;web" ^
    --add-data "assets;assets" ^
    --hidden-import=DrissionPage ^
    --hidden-import=img2pdf ^
    --hidden-import=webview ^
    --hidden-import=pythonnet ^
    --collect-submodules=webview ^
    main.py

echo.
echo ========================================
echo   打包完成! EXE 位于 dist\ 目录
echo ========================================
pause
