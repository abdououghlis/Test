@echo off
REM ==========================================================
REM  Compilation de PaieDZ en un seul fichier .exe (Windows)
REM ==========================================================
cd /d "%~dp0"

REM --- 1. Python doit disposer de tkinter (option "tcl/tk and IDLE" de l'installeur)
python -c "import tkinter; tkinter.Tcl()" 2>nul
if errorlevel 1 goto :no_tk

REM --- 2. Environnement virtuel (recree s'il a ete fait avec un Python sans tkinter)
if exist .venv (
    .venv\Scripts\python.exe -c "import tkinter; tkinter.Tcl()" 2>nul
    if errorlevel 1 rmdir /s /q .venv
)
if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat

python -c "import tkinter; tkinter.Tcl()" 2>nul
if errorlevel 1 goto :no_tk

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Installation des bibliotheques impossible : verifiez la connexion Internet.
    pause
    exit /b 1
)

python -m pytest -q
if errorlevel 1 (
    echo Les tests ont echoue : compilation annulee.
    pause
    exit /b 1
)

REM --- 3. Compilation (nettoyage des anciennes versions)
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

pyinstaller --noconfirm --clean --onefile --windowed ^
    --name PaieDZ ^
    --icon assets\icon.ico ^
    --add-data "tax_config.json;." ^
    --add-data "assets;assets" ^
    --collect-data customtkinter ^
    --hidden-import tkinter ^
    --hidden-import PIL._tkinter_finder ^
    --exclude-module pytest ^
    main.py
if errorlevel 1 (
    echo La compilation a echoue.
    pause
    exit /b 1
)

REM --- 4. Verification de l'executable genere
start /wait "" dist\PaieDZ.exe --selftest selftest.txt
type selftest.txt
findstr /c:"ECHEC" selftest.txt >nul
if not errorlevel 1 (
    echo.
    echo L'executable genere est incomplet : envoyez le texte ci-dessus au support.
    pause
    exit /b 1
)

echo.
echo Executable genere et verifie : dist\PaieDZ.exe
pause
exit /b 0

:no_tk
echo.
echo ================================================================
echo  ERREUR : votre Python n'inclut pas tkinter (interface graphique).
echo.
echo  1. Panneau de configuration ^> Programmes ^> Python 3.x
echo     ^> Modifier ^> Modify ^> cochez "tcl/tk and IDLE" ^> Next ^> Install
echo     (ou reinstallez Python depuis python.org en laissant cette option cochee)
echo  2. Relancez build.bat
echo ================================================================
pause
exit /b 1
