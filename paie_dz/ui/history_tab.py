"""Onglet « Historique » : bulletins archivés, réouverture, régénération, journal Excel."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import customtkinter as ctk

from .. import paths
from ..services import PayrollService
from ..utils import MOIS_FR, fmt_money, periode_label
from .widgets import FONT_TITLE, confirm, error, info, make_tree

TOUS = "Tous"


class HistoryTab(ctk.CTkFrame):
    def __init__(self, master: Any, service: PayrollService):
        super().__init__(master, fg_color="transparent")
        self.service = service
        self.db = service.db
        self.rows: dict[str, dict[str, Any]] = {}
        self._build()
        self.refresh()

    def _build(self) -> None:
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(10, 5))
        ctk.CTkLabel(top, text="Historique des bulletins", font=FONT_TITLE).pack(side="left")

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(bar, text="Année").pack(side="left")
        self.year_var = ctk.StringVar(value=TOUS)
        self.year_menu = ctk.CTkOptionMenu(bar, values=[TOUS], variable=self.year_var, width=100,
                                           command=lambda _v: self.refresh())
        self.year_menu.pack(side="left", padx=(5, 15))
        ctk.CTkLabel(bar, text="Mois").pack(side="left")
        self.month_var = ctk.StringVar(value=TOUS)
        ctk.CTkOptionMenu(bar, values=[TOUS] + MOIS_FR, variable=self.month_var, width=130,
                          command=lambda _v: self.refresh()).pack(side="left", padx=5)
        self.total_label = ctk.CTkLabel(bar, text="")
        self.total_label.pack(side="right")

        self.tree = make_tree(self, [
            ("periode", "Période", 130, "w"), ("matricule", "Matricule", 80, "center"),
            ("nom", "Nom et prénom", 220, "w"), ("poste", "Salaire de poste", 120, "e"),
            ("irg", "IRG", 100, "e"), ("net", "Net à payer", 120, "e"), ("date", "Généré le", 130, "center"),
        ], height=18)
        self.tree.container.pack(fill="both", expand=True, padx=10, pady=5)
        self.tree.bind("<Double-1>", lambda _e: self.open_pdf())

        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.pack(fill="x", padx=10, pady=(5, 10))
        ctk.CTkButton(actions, text="📄 Ouvrir le PDF", command=self.open_pdf).pack(side="left", padx=4)
        ctk.CTkButton(actions, text="🔄 Régénérer le PDF", command=self.regenerate).pack(side="left", padx=4)
        ctk.CTkButton(actions, text="📂 Dossier des bulletins", fg_color="gray40",
                      command=lambda: paths.open_file(paths.data_dir() / "Bulletins")).pack(side="left", padx=4)
        ctk.CTkButton(actions, text="📊 Journal Excel de la période", fg_color="gray40",
                      command=self.export_journal).pack(side="left", padx=4)
        ctk.CTkButton(actions, text="🗑 Supprimer", fg_color="#B03A2E", hover_color="#922B21",
                      command=self.delete).pack(side="right", padx=4)

    def refresh(self) -> None:
        years = [TOUS] + [str(y) for y in self.db.payslip_years()]
        self.year_menu.configure(values=years)
        if self.year_var.get() not in years:
            self.year_var.set(TOUS)
        annee = None if self.year_var.get() == TOUS else int(self.year_var.get())
        mois = None if self.month_var.get() == TOUS else MOIS_FR.index(self.month_var.get()) + 1
        self.tree.delete(*self.tree.get_children())
        self.rows.clear()
        total = 0.0
        for i, slip in enumerate(self.db.list_payslips(annee, mois)):
            res = slip["result"]
            iid = str(slip["id"])
            self.rows[iid] = slip
            total += res.net_a_payer
            self.tree.insert("", "end", iid=iid, tags=("odd",) if i % 2 else (), values=(
                periode_label(slip["annee"], slip["mois"]), slip["matricule"], slip["nom_complet"],
                fmt_money(res.salaire_poste), fmt_money(res.irg.irg_final), fmt_money(res.net_a_payer),
                slip["created_at"]))
        self.total_label.configure(text=f"{len(self.rows)} bulletin(s) - Total net : {fmt_money(total)} DA")

    def _selected(self) -> dict[str, Any] | None:
        sel = self.tree.selection()
        if not sel:
            error("Historique", "Sélectionnez un bulletin.")
            return None
        return self.rows.get(sel[0])

    def open_pdf(self) -> None:
        slip = self._selected()
        if not slip:
            return
        path = Path(slip["pdf_path"])
        if not path.exists():
            path = self.service.regenerate_pdf(slip)
        paths.open_file(path)

    def regenerate(self) -> None:
        slip = self._selected()
        if slip:
            paths.open_file(self.service.regenerate_pdf(slip))

    def delete(self) -> None:
        slip = self._selected()
        if slip and confirm("Supprimer", f"Supprimer le bulletin de {slip['nom_complet']} "
                                         f"({periode_label(slip['annee'], slip['mois'])}) de l'historique ?\n"
                                         "Le fichier PDF sera également supprimé."):
            Path(slip["pdf_path"]).unlink(missing_ok=True)
            self.db.delete_payslip(slip["id"])
            self.refresh()

    def export_journal(self) -> None:
        if self.year_var.get() == TOUS or self.month_var.get() == TOUS:
            slip = self._selected() if self.tree.selection() else None
            if not slip:
                error("Journal de paie", "Choisissez une année et un mois (ou sélectionnez un bulletin de la période).")
                return
            annee, mois = slip["annee"], slip["mois"]
        else:
            annee, mois = int(self.year_var.get()), MOIS_FR.index(self.month_var.get()) + 1
        try:
            path = self.service.export_journal(annee, mois)
        except ValueError as exc:
            error("Journal de paie", str(exc))
            return
        except PermissionError:
            error("Journal de paie", "Le fichier Excel est ouvert dans une autre application. Fermez-le puis réessayez.")
            return
        info("Journal de paie", f"Journal exporté :\n{path}")
        paths.open_file(path)
