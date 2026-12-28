@echo off
chcp 65001 >nul
echo ============================================================
echo   DICOM -^> STL Studio — Dong goi phan mem Offline (.EXE)
echo ============================================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [LOI] Khong tim thay Python. Hay cai Python 3.10+ tu https://python.org
    pause
    exit /b 1
)

echo [1/2] Cai dat thu vien dong goi (pywebview + pyinstaller)...
pip install -r requirements-desktop.txt

echo.
echo [2/2] Bien dich thanh 1 file DICOM_STL_Studio.exe duy nhat...
pyinstaller --noconfirm --clean --onefile --windowed ^
    --name "DICOM_STL_Studio" ^
    --icon "assets/app_icon.ico" ^
    --add-data "static/index.html;static" ^
    --collect-all webview ^
    --collect-all pythonnet ^
    --collect-all clr_loader ^
    --hidden-import webview.platforms.winforms ^
    --hidden-import webview.platforms.edgechromium ^
    desktop_app.py

if errorlevel 1 (
    echo.
    echo [LOI] Dong goi that bai!
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   HOAN TAT! File phan mem da san sang tai:
echo   dist\DICOM_STL_Studio.exe
echo   Ban co the copy file nay sang bat ky may Windows nao de chay OFFLINE!
echo ============================================================
pause
