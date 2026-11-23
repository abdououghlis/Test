"""Onglet « Génération de Paie » : saisie des variables, prévisualisation en temps réel, PDF et lot."""

from __future__ import annotations

from datetime import date
from typing import Any

import customtkinter as ctk

from .. import paths
from ..payroll_engine import MonthlyVariables
from ..services import PayrollService
from ..utils import MOIS_FR, fmt_money, fmt_number, parse_float, periode_label
from .widgets import FONT_SECTION, FONT_TITLE, Field, Form, confirm, error, info, make_tree, section_title

# (clé, libellé, type) des variables du mois ; "opt" = vide signifie « valeur par défaut »
VARIABLE_FIELDS = [
    ("Temps de travail", [
        ("jours_absence", "Jours d'absence non payés", "number"),
        ("heures_absence", "Heures d'absence non payées", "number"),
        ("jours_conge_paye", "Jours de congé payé (info)", "number"),
        ("jours_panier", "Jours ouvrant droit au panier (vide = auto)", "opt"),
    ]),
    ("Heures supplémentaires", [
        ("heures_sup_1", "Heures sup. majoration 1", "number"),
        ("heures_sup_2", "Heures sup. majoration 2", "number"),
        ("heures_sup_3", "Heures sup. majoration 3", "number"),
    ]),
    ("Primes du mois", [
        ("taux_pri", "Taux PRI du mois % (vide = fiche)", "opt"),
        ("taux_prc", "Taux PRC du mois % (vide = fiche)", "opt"),
        ("libelle_prime_exceptionnelle", "Libellé prime exceptionnelle", "text"),
        ("prime_exceptionnelle", "Prime exceptionnelle (cotisable)", "money"),
        ("rappel", "Rappel sur salaire (cotisable)", "money"),
        ("frais_mission", "Frais de mission / remboursements", "money"),
    ]),
    ("Retenues du mois", [
        ("acompte", "Acompte sur salaire", "money"),
        ("pret", "Remboursement de prêt", "money"),
        ("opposition", "Opposition sur salaire", "money"),
        ("autres_retenues", "Autres retenues", "money"),
    ]),
]
OPTIONAL_KEYS = {key for _, fields in VARIABLE_FIELDS for key, _, kind in fields if kind == "opt"}


class PayrollTab(ctk.CTkFrame):
    def __init__(self, master: Any, service: PayrollService, on_generated: Any):
        super().__init__(master, fg_color="transparent")
        self.service = service
        self.db = service.db
        self.on_generated = on_generated
        self.form = Form()
        self.employees: dict[str, dict[str, Any]] = {}
        self._pending: str | None = None
        self._loading = False
        self._build()
        self.refresh_employees()

    # ------------------------------------------------------------------ Construction
    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=0, minsize=420)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(self, text="Génération de la paie", font=FONT_TITLE).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(10, 5))

        # ---------------- Colonne gauche : sélection + variables
        left = ctk.CTkScrollableFrame(self, width=410)
        left.grid(row=1, column=0, sticky="nsew", padx=(10, 5), pady=5)
        left.grid_columnconfigure((0, 1), weight=1)

        section_title(left, "Période et salarié").grid(row=0, column=0, columnspan=2, sticky="w", padx=5, pady=(5, 0))
        today = date.today()
        ctk.CTkLabel(left, text="Mois").grid(row=1, column=0, sticky="w", padx=5)
        ctk.CTkLabel(left, text="Année").grid(row=1, column=1, sticky="w", padx=5)
        self.month_var = ctk.StringVar(value=MOIS_FR[today.month - 1])
        ctk.CTkOptionMenu(left, values=MOIS_FR, variable=self.month_var,
                          command=lambda _v: self._on_selection()).grid(row=2, column=0, sticky="ew", padx=5)
        self.year_var = ctk.StringVar(value=str(today.year))
        ctk.CTkOptionMenu(left, values=[str(y) for y in range(today.year - 5, today.year + 2)],
                          variable=self.year_var, command=lambda _v: self._on_selection()).grid(
            row=2, column=1, sticky="ew", padx=5)
        ctk.CTkLabel(left, text="Salarié").grid(row=3, column=0, columnspan=2, sticky="w", padx=5, pady=(8, 0))
        self.employee_var = ctk.StringVar()
        self.employee_menu = ctk.CTkOptionMenu(left, values=[""], variable=self.employee_var,
                                               command=lambda _v: self._on_selection(), dynamic_resizing=False)
        self.employee_menu.grid(row=4, column=0, columnspan=2, sticky="ew", padx=5)

        row = 5
        hs = self.service.config.majorations_hs
        for title, fields in VARIABLE_FIELDS:
            section_title(left, title).grid(row=row, column=0, columnspan=2, sticky="w", padx=5, pady=(12, 0))
            row += 1
            for i, (key, label, kind) in enumerate(fields):
                if key.startswith("heures_sup_"):
                    label = f"Heures sup. à {int(round(hs[int(key[-1]) - 1] * 100))} %"
                field_kind = "number" if kind == "opt" else kind
                field = Field(left, key, label, field_kind, width=180, on_change=self._schedule_preview)
                self.form.add(field).grid(row=row + i // 2, column=i % 2, sticky="ew", padx=5, pady=3)
            row += (len(fields) + 1) // 2

        # ---------------- Boutons
        actions = ctk.CTkFrame(left, fg_color="transparent")
        actions.grid(row=row + 1, column=0, columnspan=2, sticky="ew", pady=(15, 5))
        actions.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkButton(actions, text="💾 Enregistrer les variables", command=self.save_variables).grid(
            row=0, column=0, sticky="ew", padx=4, pady=3)
        ctk.CTkButton(actions, text="↺ Réinitialiser", fg_color="gray40", command=self.reset_variables).grid(
            row=0, column=1, sticky="ew", padx=4, pady=3)
        ctk.CTkButton(actions, text="📄 Générer le bulletin PDF", height=38, fg_color="#2E7D32",
                      hover_color="#1B5E20", command=self.generate_one).grid(
            row=1, column=0, columnspan=2, sticky="ew", padx=4, pady=3)
        ctk.CTkButton(actions, text="📚 Générer en lot (tous les actifs)", command=self.generate_batch).grid(
            row=2, column=0, columnspan=2, sticky="ew", padx=4, pady=3)
        ctk.CTkButton(actions, text="📊 Exporter le journal de paie (Excel)", fg_color="gray40",
                      command=self.export_journal).grid(row=3, column=0, columnspan=2, sticky="ew", padx=4, pady=3)

        # ---------------- Colonne droite : prévisualisation
        right = ctk.CTkFrame(self)
        right.grid(row=1, column=1, sticky="nsew", padx=(5, 10), pady=5)
        right.grid_rowconfigure(2, weight=1)
        right.grid_columnconfigure(0, weight=1)
        self.preview_title = ctk.CTkLabel(right, text="Prévisualisation", font=FONT_SECTION, anchor="w")
        self.preview_title.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 0))
        self.preview_info = ctk.CTkLabel(right, text="", anchor="w", text_color="gray")
        self.preview_info.grid(row=1, column=0, sticky="ew", padx=10)
        self.tree = make_tree(right, [
            ("code", "Code", 55, "center"), ("libelle", "Désignation", 260, "w"),
            ("base", "Base", 100, "e"), ("taux", "Nb / Taux", 110, "center"),
            ("gain", "Gains", 110, "e"), ("retenue", "Retenues", 110, "e"),
        ], height=14)
        self.tree.container.grid(row=2, column=0, sticky="nsew", padx=10, pady=8)
        self.tree.tag_configure("legal", foreground="#B03A2E")

        cards = ctk.CTkFrame(right, fg_color="transparent")
        cards.grid(row=3, column=0, sticky="ew", padx=10, pady=(0, 10))
        self.cards: dict[str, ctk.CTkLabel] = {}
        labels = [("salaire_poste", "Salaire de poste"), ("salaire_brut", "Salaire brut"),
                  ("retenue_ss", "Retenue SS"), ("salaire_imposable", "Salaire imposable"),
                  ("irg", "Retenue IRG"), ("net", "NET À PAYER")]
        for i, (key, label) in enumerate(labels):
            cards.grid_columnconfigure(i, weight=1)
            is_net = key == "net"
            box = ctk.CTkFrame(cards, fg_color=("#E2EFDA", "#1E4620") if is_net else ("#DCE6F1", "#24364d"))
            box.grid(row=0, column=i, sticky="ew", padx=3)
            ctk.CTkLabel(box, text=label, font=("Segoe UI", 11)).pack(padx=6, pady=(6, 0))
            value = ctk.CTkLabel(box, text="0,00", font=("Segoe UI", 15 if is_net else 13, "bold"))
            value.pack(padx=6, pady=(0, 6))
            self.cards[key] = value

    # ------------------------------------------------------------------ Sélection
    def period(self) -> tuple[int, int]:
        return int(self.year_var.get()), MOIS_FR.index(self.month_var.get()) + 1

    def refresh_employees(self) -> None:
        current = self.employee_var.get()
        self.employees = {
            f"{e['matricule']} - {e['nom']} {e['prenom']}": e for e in self.db.list_employees(actifs_seulement=True)
        }
        labels = list(self.employees) or ["(aucun employé actif)"]
        self.employee_menu.configure(values=labels)
        self.employee_var.set(current if current in self.employees else labels[0])
        self._on_selection()

    def current_employee(self) -> dict[str, Any] | None:
        emp = self.employees.get(self.employee_var.get())
        return self.db.get_employee(emp["id"]) if emp else None

    def _on_selection(self) -> None:
        """Charge les variables enregistrées du salarié pour la période choisie."""
        emp = self.current_employee()
        self._loading = True
        try:
            data = self.service.variables_for(emp["id"], *self.period()) if emp else MonthlyVariables().to_dict()
            self._fill_variables(data)
        finally:
            self._loading = False
        self.update_preview()

    def _fill_variables(self, data: dict[str, Any]) -> None:
        for key, field in self.form.fields.items():
            value = data.get(key)
            if key in OPTIONAL_KEYS:
                field.var.set("" if value is None else fmt_number(float(value)))
            elif field.kind == "text":
                field.set(value or "Prime exceptionnelle")
            else:
                field.var.set("" if not value else fmt_number(float(value)))

    def variables(self) -> dict[str, Any]:
        data = MonthlyVariables().to_dict()
        for key, field in self.form.fields.items():
            raw = str(field.var.get()).strip()
            if key in OPTIONAL_KEYS:
                data[key] = parse_float(raw) if raw else None
            elif field.kind == "text":
                data[key] = raw or "Prime exceptionnelle"
            else:
                data[key] = parse_float(raw)
        return data

    # ------------------------------------------------------------------ Prévisualisation
    def _schedule_preview(self) -> None:
        if self._loading:
            return
        if self._pending:
            self.after_cancel(self._pending)
        self._pending = self.after(250, self.update_preview)

    def update_preview(self) -> None:
        self._pending = None
        self.tree.delete(*self.tree.get_children())
        emp = self.current_employee()
        annee, mois = self.period()
        if not emp:
            self.preview_title.configure(text="Prévisualisation - aucun salarié sélectionné")
            self.preview_info.configure(text="Ajoutez des employés actifs dans l'onglet « Employés ».")
            for label in self.cards.values():
                label.configure(text="0,00")
            return
        errors = self.form.errors()
        if errors:
            self.preview_info.configure(text=errors[0])
            return
        result = self.service.compute(emp, annee, mois, self.variables())
        self.preview_title.configure(text=f"{emp['nom']} {emp['prenom']} - {periode_label(annee, mois)}")
        self.preview_info.configure(
            text=f"Ancienneté : {result.anciennete_annees} an(s)  |  Jours travaillés : {result.jours_travailles:g}  |  "
                 f"Taux horaire : {fmt_money(result.taux_horaire)} DA  |  IRG : {result.irg.regime}  |  "
                 f"Barème : {result.config_version}")
        for i, line in enumerate(result.lignes):
            tags = ["odd"] if i % 2 else []
            if line.categorie == "retenue_legale":
                tags.append("legal")
            self.tree.insert("", "end", tags=tags, values=(
                line.code, line.libelle, fmt_money(line.base) if line.base else "", line.taux,
                fmt_money(line.gain) if line.gain else "", fmt_money(line.retenue) if line.retenue else ""))
        self.tree.insert("", "end", values=("", "TOTAUX", "", "", fmt_money(result.total_gains),
                                            fmt_money(result.total_retenues)))
        for key, value in (("salaire_poste", result.salaire_poste), ("salaire_brut", result.salaire_brut),
                           ("retenue_ss", result.retenue_ss), ("salaire_imposable", result.salaire_imposable),
                           ("irg", result.irg.irg_final), ("net", result.net_a_payer)):
            self.cards[key].configure(text=fmt_money(value))

    # ------------------------------------------------------------------ Actions
    def _check(self) -> dict[str, Any] | None:
        emp = self.current_employee()
        if not emp:
            error("Paie", "Aucun salarié actif sélectionné.")
            return None
        errors = self.form.errors()
        if errors:
            error("Variables invalides", "\n".join(errors))
            return None
        return emp

    def save_variables(self) -> None:
        emp = self._check()
        if emp:
            self.db.save_variables(emp["id"], *self.period(), self.variables())
            info("Variables", "Variables du mois enregistrées. Elles seront utilisées lors de la génération en lot.")

    def reset_variables(self) -> None:
        self._loading = True
        try:
            self._fill_variables(MonthlyVariables().to_dict())
        finally:
            self._loading = False
        self.update_preview()

    def generate_one(self) -> None:
        emp = self._check()
        if not emp:
            return
        annee, mois = self.period()
        try:
            path = self.service.generate(emp, annee, mois, self.variables())
        except Exception as exc:
            error("Génération du bulletin", f"Impossible de générer le PDF :\n{exc}")
            return
        self.on_generated()
        try:
            paths.open_file(path)
        except OSError:
            info("Bulletin généré", f"Bulletin enregistré :\n{path}")

    def generate_batch(self) -> None:
        annee, mois = self.period()
        nb = len(self.db.list_employees(actifs_seulement=True))
        if not nb:
            error("Paie en lot", "Aucun salarié actif.")
            return
        if not confirm("Paie en lot", f"Générer les bulletins de {periode_label(annee, mois)} pour {nb} salarié(s) actif(s) ?\n\n"
                                      "Les variables enregistrées de chaque salarié seront utilisées "
                                      "(mois complet sans variable par défaut).\n"
                                      "Les bulletins existants de la période seront remplacés."):
            return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            report = self.service.generate_batch(annee, mois)
        finally:
            self.configure(cursor="")
        self.on_generated()
        message = f"{len(report.generated)} bulletin(s) généré(s) dans :\n{paths.bulletins_dir(annee, mois)}"
        if report.errors:
            message += "\n\nErreurs :\n" + "\n".join(report.errors)
        info("Paie en lot", message)
        paths.open_file(paths.bulletins_dir(annee, mois))

    def export_journal(self) -> None:
        annee, mois = self.period()
        try:
            path = self.service.export_journal(annee, mois)
        except ValueError as exc:
            error("Journal de paie", str(exc))
            return
        except PermissionError:
            error("Journal de paie", "Le fichier Excel est ouvert dans une autre application. Fermez-le puis réessayez.")
            return
        paths.open_file(path)
