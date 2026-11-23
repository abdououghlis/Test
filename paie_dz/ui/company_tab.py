"""Onglet « Paramètres Société » : en-tête, pied de page, logo et cachet."""

from __future__ import annotations

import shutil
from pathlib import Path
from tkinter import filedialog
from typing import Any, Callable

import customtkinter as ctk
from PIL import Image

from .. import paths
from ..database import Database
from .widgets import FONT_TITLE, Field, Form, error, info, section_title

FORMES = ["SARL", "EURL", "SPA", "SNC", "SCS", "SPAS", "SPASU", "Entreprise individuelle", "EPIC", "EPA", "Association"]


class CompanyTab(ctk.CTkScrollableFrame):
    def __init__(self, master: Any, db: Database, on_config_reload: Callable[[], str]):
        super().__init__(master, fg_color="transparent")
        self.db = db
        self.on_config_reload = on_config_reload
        self.form = Form()
        self.logo_path = ""
        self.cachet_path = ""
        self._build()
        self.load()

    # ------------------------------------------------------------------ Construction
    def _build(self) -> None:
        self.grid_columnconfigure((0, 1, 2), weight=1)
        ctk.CTkLabel(self, text="Paramètres de la société", font=FONT_TITLE).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(10, 5))

        # ---- En-tête
        section_title(self, "En-tête du bulletin").grid(row=1, column=0, columnspan=3, sticky="w", padx=10, pady=(10, 0))
        f = self.form
        f.add(Field(self, "raison_sociale", "Raison sociale", required=True)).grid(row=2, column=0, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "forme_juridique", "Forme juridique", "combo", FORMES)).grid(row=2, column=1, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "adresse", "Adresse")).grid(row=2, column=2, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "code_postal", "Code postal")).grid(row=3, column=0, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "ville", "Commune / Ville")).grid(row=3, column=1, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "wilaya", "Wilaya")).grid(row=3, column=2, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "cnas_employeur", "N° Employeur CNAS")).grid(row=4, column=0, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "nif", "NIF (Identification fiscale)")).grid(row=4, column=1, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "nis", "NIS (Identification statistique)")).grid(row=4, column=2, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "article_imposition", "Article d'imposition (AI)")).grid(row=5, column=0, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "registre_commerce", "Registre de Commerce (RC)")).grid(row=5, column=1, sticky="ew", padx=10, pady=4)

        logo_frame = ctk.CTkFrame(self)
        logo_frame.grid(row=6, column=0, columnspan=3, sticky="ew", padx=10, pady=8)
        ctk.CTkLabel(logo_frame, text="Logo de l'entreprise (PNG/JPG)").pack(side="left", padx=10, pady=10)
        ctk.CTkButton(logo_frame, text="Importer…", width=110, command=self._choose_logo).pack(side="left", padx=5)
        ctk.CTkButton(logo_frame, text="Retirer", width=80, fg_color="gray40",
                      command=lambda: self._set_logo("")).pack(side="left", padx=5)
        self.logo_preview = ctk.CTkLabel(logo_frame, text="Aucun logo", width=160, height=70)
        self.logo_preview.pack(side="left", padx=20)

        # ---- Pied de page
        section_title(self, "Pied de page et signature").grid(row=7, column=0, columnspan=3, sticky="w", padx=10, pady=(15, 0))
        f.add(Field(self, "telephone", "Téléphone")).grid(row=8, column=0, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "email", "Email")).grid(row=8, column=1, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "site_web", "Site web")).grid(row=8, column=2, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "mentions_legales", "Mentions légales (vide = texte par défaut)", "textarea")).grid(
            row=9, column=0, columnspan=3, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "signataire", "Nom du signataire")).grid(row=10, column=0, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "fonction_signataire", "Qualité du signataire")).grid(row=10, column=1, sticky="ew", padx=10, pady=4)
        f.add(Field(self, "afficher_cachet", "Apposer le cachet / la signature numérique", "check")).grid(
            row=10, column=2, sticky="sw", padx=10, pady=8)

        cachet_frame = ctk.CTkFrame(self)
        cachet_frame.grid(row=11, column=0, columnspan=3, sticky="ew", padx=10, pady=8)
        ctk.CTkLabel(cachet_frame, text="Cachet / signature numérique (PNG transparent conseillé)").pack(
            side="left", padx=10, pady=10)
        ctk.CTkButton(cachet_frame, text="Importer…", width=110, command=self._choose_cachet).pack(side="left", padx=5)
        ctk.CTkButton(cachet_frame, text="Retirer", width=80, fg_color="gray40",
                      command=lambda: self._set_cachet("")).pack(side="left", padx=5)
        self.cachet_preview = ctk.CTkLabel(cachet_frame, text="Aucun cachet", width=160, height=70)
        self.cachet_preview.pack(side="left", padx=20)

        # ---- Actions
        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=12, column=0, columnspan=3, sticky="ew", padx=10, pady=15)
        ctk.CTkButton(actions, text="💾  Enregistrer les paramètres", height=38, command=self.save).pack(side="left")
        ctk.CTkButton(actions, text="Ouvrir tax_config.json", fg_color="gray40",
                      command=lambda: paths.open_file(paths.tax_config_path())).pack(side="left", padx=10)
        ctk.CTkButton(actions, text="Recharger la configuration fiscale", fg_color="gray40",
                      command=self._reload_config).pack(side="left")
        ctk.CTkButton(actions, text="Ouvrir le dossier des données", fg_color="gray40",
                      command=lambda: paths.open_file(paths.data_dir())).pack(side="left", padx=10)

    # ------------------------------------------------------------------ Images
    def _import_image(self, prefix: str) -> str:
        source = filedialog.askopenfilename(
            title="Choisir une image", filetypes=[("Images", "*.png *.jpg *.jpeg"), ("Tous les fichiers", "*.*")])
        if not source:
            return ""
        try:
            Image.open(source).verify()
        except Exception:
            error("Image invalide", "Le fichier sélectionné n'est pas une image PNG/JPG valide.")
            return ""
        target = paths.images_dir() / f"{prefix}{Path(source).suffix.lower()}"
        if Path(source).resolve() != target.resolve():
            shutil.copyfile(source, target)
        return str(target)

    def _choose_logo(self) -> None:
        path = self._import_image("logo")
        if path:
            self._set_logo(path)

    def _choose_cachet(self) -> None:
        path = self._import_image("cachet")
        if path:
            self._set_cachet(path)

    @staticmethod
    def _preview(label: ctk.CTkLabel, path: str, empty_text: str) -> None:
        if path and Path(path).exists():
            img = Image.open(path)
            img.thumbnail((160, 70))
            photo = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
            label.configure(image=photo, text="")
            label.image = photo  # conserve une référence
        else:
            label.configure(image=None, text=empty_text)
            label.image = None

    def _set_logo(self, path: str) -> None:
        self.logo_path = path
        self._preview(self.logo_preview, path, "Aucun logo")

    def _set_cachet(self, path: str) -> None:
        self.cachet_path = path
        self._preview(self.cachet_preview, path, "Aucun cachet")

    # ------------------------------------------------------------------ Données
    def load(self) -> None:
        data = self.db.get_company()
        self.form.load(data)
        self._set_logo(data.get("logo_path") or "")
        self._set_cachet(data.get("cachet_path") or "")

    def save(self) -> None:
        errors = self.form.errors()
        if errors:
            error("Saisie incomplète", "\n".join(errors))
            return
        data = self.form.values()
        data["logo_path"] = self.logo_path
        data["cachet_path"] = self.cachet_path
        self.db.save_company(data)
        info("Paramètres société", "Les paramètres ont été enregistrés.\nIls seront utilisés sur tous les bulletins.")

    def _reload_config(self) -> None:
        try:
            version = self.on_config_reload()
        except Exception as exc:
            error("Configuration fiscale", f"Le fichier tax_config.json est invalide :\n{exc}")
            return
        info("Configuration fiscale", f"Configuration rechargée avec succès.\nVersion : {version}")
