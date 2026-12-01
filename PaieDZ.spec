# -*- mode: python ; coding: utf-8 -*-
# Spécification PyInstaller : exécutable Windows unique, sans console.
# Utilisation : pyinstaller --noconfirm --clean PaieDZ.spec

from PyInstaller.utils.hooks import collect_data_files

datas = [
    ("tax_config.json", "."),
    ("assets", "assets"),
]
datas += collect_data_files("customtkinter")  # thèmes JSON et polices de CustomTkinter

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=["tkinter", "PIL._tkinter_finder"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["pytest", "numpy", "matplotlib"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="PaieDZ",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,          # pas de console noire en arrière-plan
    icon="assets/icon.ico",
)
