@echo off
cd /d "%~dp0"
echo Teknik Servis ve Tamir Takip Sistemi
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>&1
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
    if errorlevel 1 goto hata
)
".venv\Scripts\python.exe" -c "import flask" >nul 2>&1
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto hata
)
echo.
echo Tarayicida http://127.0.0.1:5000 adresini acin.
echo Kapatmak icin Ctrl+C tuslarina basin.
".venv\Scripts\python.exe" app.py
pause
exit /b
:hata
echo Kurulum basarisiz. Python 3.10+ kurulu mu ve internet baglantisi var mi kontrol edin.
pause
exit /b 1
