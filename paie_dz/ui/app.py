"""Fenêtre principale de l'application."""

from __future__ import annotations

import sys
import tkinter as tk

import customtkinter as ctk

from .. import APP_NAME, __version__, paths
from ..database import Database
from ..services import PayrollService
from .company_tab import CompanyTab
from .employees_tab import EmployeesTab
from .history_tab import HistoryTab
from .payroll_tab import PayrollTab
from .widgets import error, style_treeview


class PayrollApp(ctk.CTk):
    def __init__(self) -> None:
        ctk.set_appearance_mode("Light")
        ctk.set_default_color_theme("blue")
        super().__init__()
        self.title(f"{APP_NAME} {__version__} - Gestion de la paie (Algérie)")
        self.geometry("1280x800")
        self.minsize(1100, 680)
        self._set_icon()
        style_treeview()
        self.report_callback_exception = self._on_error

        self.db = Database(paths.database_path())
        self.service = PayrollService(self.db)

        header = ctk.CTkFrame(self, height=44, corner_radius=0, fg_color="#1F4E79")
        header.pack(fill="x")
        ctk.CTkLabel(header, text=f"  {APP_NAME}  ·  Paie conforme à la réglementation algérienne",
                     text_color="white", font=("Segoe UI", 15, "bold")).pack(side="left", pady=8)
        self.config_label = ctk.CTkLabel(header, text="", text_color="#DCE6F1")
        self.config_label.pack(side="right", padx=12)
        self._update_config_label()

        self.tabs = ctk.CTkTabview(self, command=self._on_tab_change)
        self.tabs.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        for name in ("Génération de Paie", "Employés", "Historique", "Paramètres Société"):
            self.tabs.add(name)

        self.payroll_tab = PayrollTab(self.tabs.tab("Génération de Paie"), self.service, self._on_generated)
        self.payroll_tab.pack(fill="both", expand=True)
        self.employees_tab = EmployeesTab(self.tabs.tab("Employés"), self.db, self._on_employees_changed)
        self.employees_tab.pack(fill="both", expand=True)
        self.history_tab = HistoryTab(self.tabs.tab("Historique"), self.service)
        self.history_tab.pack(fill="both", expand=True)
        self.company_tab = CompanyTab(self.tabs.tab("Paramètres Société"), self.db, self._reload_config)
        self.company_tab.pack(fill="both", expand=True)

        if not self.db.get_company().get("raison_sociale"):
            self.tabs.set("Paramètres Société")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _set_icon(self) -> None:
        try:
            if sys.platform.startswith("win"):
                self.iconbitmap(str(paths.resource_path("assets/icon.ico")))
            else:
                self.iconphoto(True, tk.PhotoImage(file=str(paths.resource_path("assets/icon.png"))))
        except (tk.TclError, OSError):
            pass

    def _update_config_label(self) -> None:
        self.config_label.configure(text=f"Barème : {self.service.config.version}   |   Données : {paths.data_dir()}")

    def _reload_config(self) -> str:
        self.service.reload_config()
        self._update_config_label()
        self.payroll_tab.update_preview()
        return self.service.config.version

    def _on_generated(self) -> None:
        self.history_tab.refresh()

    def _on_employees_changed(self) -> None:
        self.payroll_tab.refresh_employees()

    def _on_tab_change(self) -> None:
        if self.tabs.get() == "Génération de Paie":
            self.payroll_tab.refresh_employees()
        elif self.tabs.get() == "Historique":
            self.history_tab.refresh()

    def _on_error(self, exc_type, exc, tb) -> None:  # type: ignore[no-untyped-def]
        import traceback

        log = paths.data_dir() / "erreurs.log"
        with open(log, "a", encoding="utf-8") as handle:
            traceback.print_exception(exc_type, exc, tb, file=handle)
        error("Erreur inattendue", f"{exc}\n\nDétails enregistrés dans :\n{log}")

    def _on_close(self) -> None:
        self.db.close()
        self.destroy()


def run() -> None:
    try:
        app = PayrollApp()
    except Exception as exc:  # erreur de démarrage (config fiscale invalide, base verrouillée…)
        root = tk.Tk()
        root.withdraw()
        error("PaieDZ - Démarrage impossible", str(exc))
        root.destroy()
        return
    app.mainloop()
