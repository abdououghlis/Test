"""Gestion des chemins : ressources embarquées (PyInstaller) et dossier de données utilisateur."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import APP_NAME


def resource_path(relative: str) -> Path:
    """Chemin d'une ressource embarquée, compatible avec le mode « onefile » de PyInstaller.

    PyInstaller extrait les ressources dans un dossier temporaire exposé via ``sys._MEIPASS``.
    """
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


def data_dir() -> Path:
    """Dossier des données persistantes (base SQLite, configuration fiscale, bulletins).

    Windows : Documents\\PaieDZ ; autres systèmes : ~/PaieDZ.
    La variable d'environnement PAIEDZ_DATA_DIR permet de forcer un autre emplacement.
    """
    override = os.environ.get("PAIEDZ_DATA_DIR")
    if override:
        base = Path(override)
    else:
        documents = Path.home() / "Documents"
        base = (documents if documents.exists() else Path.home()) / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def database_path() -> Path:
    return data_dir() / "paie.db"


def images_dir() -> Path:
    folder = data_dir() / "images"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def bulletins_dir(year: int, month: int) -> Path:
    """Dossier d'archivage structuré : Bulletins/Année/MM-Mois/."""
    from .utils import MOIS_FR

    folder = data_dir() / "Bulletins" / str(year) / f"{month:02d}-{MOIS_FR[month - 1]}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def journaux_dir(year: int) -> Path:
    folder = data_dir() / "Journaux" / str(year)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def tax_config_path() -> Path:
    """Fichier tax_config.json modifiable par l'utilisateur.

    Au premier lancement, la version par défaut embarquée dans l'exécutable est copiée
    dans le dossier de données afin de pouvoir être éditée.
    """
    target = data_dir() / "tax_config.json"
    if not target.exists():
        shutil.copyfile(resource_path("tax_config.json"), target)
    return target


def open_file(path: Path) -> None:
    """Ouvre un fichier ou dossier avec l'application par défaut du système."""
    path = Path(path)
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
