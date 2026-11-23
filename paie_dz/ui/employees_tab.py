"""Onglet « Employés » : liste, ajout, modification et suppression des salariés."""

from __future__ import annotations

from typing import Any, Callable

import customtkinter as ctk

from ..database import Database
from ..payroll_engine import REGIMES
from ..utils import fmt_money, parse_float
from .widgets import FONT_TITLE, Field, Form, confirm, error, make_tree, section_title

CONTRATS = ["CDI", "CDD", "CTA (Contrat de travail aidé)", "DAIP / CID", "Contrat de pré-emploi", "Stage", "Temps partiel"]
SITUATIONS = ["Célibataire", "Marié(e)", "Divorcé(e)", "Veuf(ve)"]
PAIEMENTS = ["Virement bancaire", "Virement CCP", "Espèces", "Chèque"]
REGIME_LABELS = list(REGIMES.values())
REGIME_BY_LABEL = {v: k for k, v in REGIMES.items()}


class EmployeesTab(ctk.CTkFrame):
    def __init__(self, master: Any, db: Database, on_change: Callable[[], None]):
        super().__init__(master, fg_color="transparent")
        self.db = db
        self.on_change = on_change
        self._build()
        self.refresh()

    def _build(self) -> None:
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(10, 5))
        ctk.CTkLabel(top, text="Gestion des employés", font=FONT_TITLE).pack(side="left")
        ctk.CTkButton(top, text="➕  Nouvel employé", command=self.add).pack(side="right", padx=4)
        ctk.CTkButton(top, text="✏️  Modifier", command=self.edit).pack(side="right", padx=4)
        ctk.CTkButton(top, text="🗑  Supprimer", fg_color="#B03A2E", hover_color="#922B21",
                      command=self.delete).pack(side="right", padx=4)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=10, pady=5)
        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh())
        ctk.CTkEntry(bar, textvariable=self.search_var, width=320,
                     placeholder_text="Rechercher (matricule, nom, fonction, service)…").pack(side="left")
        self.only_active = ctk.IntVar(value=0)
        ctk.CTkCheckBox(bar, text="Actifs uniquement", variable=self.only_active,
                        command=self.refresh).pack(side="left", padx=15)
        self.count_label = ctk.CTkLabel(bar, text="")
        self.count_label.pack(side="right")

        self.tree = make_tree(self, [
            ("matricule", "Matricule", 80, "center"),
            ("nom", "Nom et prénom", 200, "w"),
            ("fonction", "Fonction", 160, "w"),
            ("departement", "Service", 130, "w"),
            ("contrat", "Contrat", 90, "center"),
            ("recrutement", "Recrutement", 100, "center"),
            ("salaire", "Salaire de base", 120, "e"),
            ("statut", "Statut", 70, "center"),
        ], height=20)
        self.tree.container.pack(fill="both", expand=True, padx=10, pady=(5, 10))
        self.tree.bind("<Double-1>", lambda _e: self.edit())

    def refresh(self) -> None:
        self.tree.delete(*self.tree.get_children())
        employees = self.db.list_employees(bool(self.only_active.get()), self.search_var.get().strip())
        for i, emp in enumerate(employees):
            self.tree.insert("", "end", iid=str(emp["id"]), tags=("odd",) if i % 2 else (), values=(
                emp["matricule"], f"{emp['nom']} {emp['prenom']}", emp["fonction"], emp["departement"],
                emp["type_contrat"], emp["date_recrutement"], fmt_money(emp["salaire_base"] or 0),
                "Actif" if emp["actif"] else "Inactif",
            ))
        self.count_label.configure(text=f"{len(employees)} employé(s)")

    def _selected_id(self) -> int | None:
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def add(self) -> None:
        EmployeeDialog(self, self.db, None, self._after_save)

    def edit(self) -> None:
        emp_id = self._selected_id()
        if emp_id is None:
            error("Employés", "Sélectionnez un employé dans la liste.")
            return
        EmployeeDialog(self, self.db, emp_id, self._after_save)

    def delete(self) -> None:
        emp_id = self._selected_id()
        if emp_id is None:
            error("Employés", "Sélectionnez un employé dans la liste.")
            return
        emp = self.db.get_employee(emp_id)
        if emp and confirm("Supprimer", f"Supprimer définitivement {emp['nom']} {emp['prenom']} ?\n\n"
                                        "Les bulletins déjà générés restent dans l'historique.\n"
                                        "Conseil : décochez plutôt « Actif » pour un salarié sorti."):
            self.db.delete_employee(emp_id)
            self._after_save()

    def _after_save(self) -> None:
        self.refresh()
        self.on_change()


class EmployeeDialog(ctk.CTkToplevel):
    def __init__(self, master: Any, db: Database, employee_id: int | None, on_saved: Callable[[], None]):
        super().__init__(master)
        self.db = db
        self.employee_id = employee_id
        self.on_saved = on_saved
        self.form = Form()
        self.primes: list[dict[str, Any]] = []
        self.title("Modifier l'employé" if employee_id else "Nouvel employé")
        self.geometry("900x640")
        self.minsize(820, 560)
        self._build()
        self._load()
        self.after(150, self._focus)

    def _focus(self) -> None:
        self.lift()
        self.focus_force()
        self.grab_set()

    def _build(self) -> None:
        tabs = ctk.CTkTabview(self)
        tabs.pack(fill="both", expand=True, padx=10, pady=(5, 0))
        f = self.form

        # ---------------- Identité
        t = tabs.add("Identité")
        t.grid_columnconfigure((0, 1, 2), weight=1)
        f.add(Field(t, "matricule", "Matricule", required=True)).grid(row=0, column=0, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "nom", "Nom", required=True)).grid(row=0, column=1, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "prenom", "Prénom", required=True)).grid(row=0, column=2, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "date_naissance", "Date de naissance", "date")).grid(row=1, column=0, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "lieu_naissance", "Lieu de naissance")).grid(row=1, column=1, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "numero_ss", "N° Sécurité Sociale (CNAS)")).grid(row=1, column=2, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "adresse", "Adresse")).grid(row=2, column=0, columnspan=3, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "situation_familiale", "Situation familiale", "combo", SITUATIONS)).grid(
            row=3, column=0, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "nombre_enfants", "Enfants à charge", "int")).grid(row=3, column=1, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "conjoint_sans_revenu", "Conjoint sans revenu (salaire unique)", "check")).grid(
            row=3, column=2, sticky="sw", padx=8, pady=10)
        f.add(Field(t, "handicape_retraite", "Travailleur handicapé / retraité (IRG)", "check")).grid(
            row=4, column=0, columnspan=2, sticky="w", padx=8, pady=10)
        f.add(Field(t, "beneficie_af", "Bénéficie des allocations familiales", "check")).grid(
            row=4, column=2, sticky="w", padx=8, pady=10)

        # ---------------- Poste & contrat
        t = tabs.add("Poste & contrat")
        t.grid_columnconfigure((0, 1, 2), weight=1)
        f.add(Field(t, "fonction", "Fonction / Poste occupé", required=True)).grid(row=0, column=0, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "departement", "Département / Service")).grid(row=0, column=1, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "categorie", "Catégorie")).grid(row=0, column=2, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "echelon", "Échelon")).grid(row=1, column=0, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "date_recrutement", "Date de recrutement", "date", required=True)).grid(
            row=1, column=1, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "type_contrat", "Type de contrat", "combo", CONTRATS)).grid(row=1, column=2, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "date_fin_contrat", "Fin de contrat (CDD)", "date")).grid(row=2, column=0, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "mode_paiement", "Mode de paiement", "combo", PAIEMENTS)).grid(row=2, column=1, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "banque", "Banque / Agence")).grid(row=2, column=2, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "rib", "RIB / N° CCP (clé)")).grid(row=3, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "actif", "Salarié actif (inclus dans la paie en lot)", "check")).grid(
            row=3, column=2, sticky="sw", padx=8, pady=10)

        # ---------------- Rémunération
        t = tabs.add("Rémunération")
        t.grid_columnconfigure((0, 1, 2), weight=1)
        section_title(t, "Éléments cotisables et imposables").grid(row=0, column=0, columnspan=3, sticky="w", padx=8)
        f.add(Field(t, "salaire_base", "Salaire de base mensuel (DA)", "money", required=True)).grid(
            row=1, column=0, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "taux_iep", "Taux IEP / année (%) – vide = défaut", "number")).grid(
            row=1, column=1, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "indemnite_nuisance", "Indemnité de nuisance (DA)", "money")).grid(row=1, column=2, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "indemnite_danger", "Indemnité de danger (DA)", "money")).grid(row=2, column=0, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "indemnite_astreinte", "Indemnité d'astreinte (DA)", "money")).grid(row=2, column=1, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "taux_pri", "Taux PRI (% du salaire de base)", "number")).grid(row=2, column=2, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "taux_prc", "Taux PRC (% du salaire de base)", "number")).grid(row=3, column=0, sticky="ew", padx=8, pady=4)
        section_title(t, "Éléments imposables non cotisables").grid(row=4, column=0, columnspan=3, sticky="w", padx=8, pady=(10, 0))
        f.add(Field(t, "panier_jour", "Indemnité de panier / jour (DA)", "money")).grid(row=5, column=0, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "transport_mensuel", "Indemnité de transport / mois (DA)", "money")).grid(
            row=5, column=1, sticky="ew", padx=8, pady=4)
        section_title(t, "Non cotisables, non imposables / retenues fixes").grid(
            row=6, column=0, columnspan=3, sticky="w", padx=8, pady=(10, 0))
        f.add(Field(t, "indemnite_zone", "Indemnité de zone géographique (DA)", "money")).grid(
            row=7, column=0, sticky="ew", padx=8, pady=4)
        f.add(Field(t, "mutuelle", "Retenue mutuelle / mois (DA)", "money")).grid(row=7, column=1, sticky="ew", padx=8, pady=4)

        # ---------------- Primes fixes personnalisées
        t = tabs.add("Primes fixes")
        ctk.CTkLabel(t, text="Primes mensuelles fixes spécifiques à ce salarié (s'ajoutent à chaque bulletin).",
                     anchor="w").pack(fill="x", padx=8, pady=(5, 5))
        row = ctk.CTkFrame(t, fg_color="transparent")
        row.pack(fill="x", padx=8)
        self.prime_libelle = ctk.CTkEntry(row, placeholder_text="Libellé (ex. Prime de caisse)", width=260)
        self.prime_libelle.pack(side="left", padx=(0, 6))
        self.prime_montant = ctk.CTkEntry(row, placeholder_text="Montant DA", width=120)
        self.prime_montant.pack(side="left", padx=6)
        self.prime_regime = ctk.CTkComboBox(row, values=REGIME_LABELS, width=270)
        self.prime_regime.set(REGIME_LABELS[0])
        self.prime_regime.pack(side="left", padx=6)
        ctk.CTkButton(row, text="Ajouter", width=80, command=self._add_prime).pack(side="left", padx=6)
        self.primes_tree = make_tree(t, [
            ("libelle", "Libellé", 260, "w"), ("montant", "Montant", 120, "e"), ("regime", "Régime", 280, "w"),
        ], height=8)
        self.primes_tree.container.pack(fill="both", expand=True, padx=8, pady=8)
        ctk.CTkButton(t, text="Retirer la prime sélectionnée", fg_color="gray40",
                      command=self._remove_prime).pack(anchor="w", padx=8, pady=(0, 8))

        # ---------------- Boutons
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(fill="x", padx=10, pady=10)
        ctk.CTkButton(buttons, text="💾  Enregistrer", command=self._save).pack(side="right", padx=4)
        ctk.CTkButton(buttons, text="Annuler", fg_color="gray40", command=self.destroy).pack(side="right", padx=4)
        ctk.CTkLabel(buttons, text="* champs obligatoires", text_color="gray").pack(side="left")

    # ------------------------------------------------------------------ Primes
    def _render_primes(self) -> None:
        self.primes_tree.delete(*self.primes_tree.get_children())
        for i, prime in enumerate(self.primes):
            self.primes_tree.insert("", "end", iid=str(i), values=(
                prime["libelle"], fmt_money(prime["montant"]), REGIMES.get(prime["regime"], prime["regime"])))

    def _add_prime(self) -> None:
        libelle = self.prime_libelle.get().strip()
        montant = parse_float(self.prime_montant.get(), -1)
        if not libelle or montant <= 0:
            error("Prime", "Saisissez un libellé et un montant positif.", parent=self)
            return
        self.primes.append({"libelle": libelle, "montant": montant,
                            "regime": REGIME_BY_LABEL.get(self.prime_regime.get(), "cotisable")})
        self.prime_libelle.delete(0, "end")
        self.prime_montant.delete(0, "end")
        self._render_primes()

    def _remove_prime(self) -> None:
        sel = self.primes_tree.selection()
        if sel:
            del self.primes[int(sel[0])]
            self._render_primes()

    # ------------------------------------------------------------------ Données
    def _load(self) -> None:
        if self.employee_id:
            emp = self.db.get_employee(self.employee_id) or {}
            self.form.load(emp)
            self.form.fields["taux_iep"].set(emp.get("taux_iep"))
            self.primes = self.db.get_primes(self.employee_id)
        else:
            self.form.load({"matricule": self.db.next_matricule(), "situation_familiale": "Célibataire",
                            "type_contrat": "CDI", "mode_paiement": "Virement bancaire", "nombre_enfants": 0,
                            "actif": 1, "beneficie_af": 1})
        self._render_primes()

    def _save(self) -> None:
        errors = self.form.errors()
        values = self.form.values()
        if not errors and values["salaire_base"] <= 0:
            errors.append("Le salaire de base doit être supérieur à zéro.")
        if not errors and self.db.matricule_exists(values["matricule"], self.employee_id):
            errors.append(f"Le matricule « {values['matricule']} » est déjà attribué.")
        if errors:
            error("Saisie invalide", "\n".join(errors), parent=self)
            return
        raw_iep = self.form.fields["taux_iep"].var.get().strip()
        values["taux_iep"] = parse_float(raw_iep) if raw_iep else None
        values["nom"] = values["nom"].upper()
        self.db.save_employee(values, self.primes, self.employee_id)
        self.on_saved()
        self.destroy()
