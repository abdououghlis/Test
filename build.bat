@echo off
REM ==========================================================
REM  Compilation de PaieDZ en un seul fichier .exe (Windows)
REM ==========================================================
cd /d "%~dp0"

if not exist .venv (
    py -3.11 -m venv .venv || python -m venv .venv
)
call .venv\Scripts\activate.bat

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

python -m pytest -q
if errorlevel 1 (
    echo Les tests ont echoue : compilation annulee.
    pause
    exit /b 1
)

pyinstaller --noconfirm --clean --onefile --windowed ^
    --name PaieDZ ^
    --icon assets\icon.ico ^
    --add-data "tax_config.json;." ^
    --add-data "assets;assets" ^
    --collect-data customtkinter ^
    --hidden-import PIL._tkinter_finder ^
    --exclude-module pytest ^
    main.py

echo.
echo Executable genere : dist\PaieDZ.exe
pause
