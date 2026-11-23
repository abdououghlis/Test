"""Couche de services : orchestre base de données, moteur de paie, PDF et Excel.

L'interface graphique n'appelle que ce module, ce qui garde le calcul et la persistance
testables sans interface.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import paths
from .database import Database
from .excel_export import export_journal
from .payroll_engine import MonthlyVariables, PayrollEngine, PayslipResult, TaxConfig
from .pdf_generator import PayslipPDF, payslip_filename


@dataclass
class BatchReport:
    generated: list[Path]
    errors: list[str]


class PayrollService:
    def __init__(self, db: Database, config_path: Path | None = None):
        self.db = db
        self.config_path = config_path or paths.tax_config_path()
        self.reload_config()

    def reload_config(self) -> None:
        self.config = TaxConfig.load(self.config_path)
        self.engine = PayrollEngine(self.config)

    # ------------------------------------------------------------------ Calcul
    def compute(self, employee: dict[str, Any], annee: int, mois: int,
                variables: dict[str, Any] | None = None) -> PayslipResult:
        pay_data = self.db.employee_pay_data(employee)
        return self.engine.compute(pay_data, MonthlyVariables.from_dict(variables), annee, mois)

    def variables_for(self, employee_id: int, annee: int, mois: int) -> dict[str, Any]:
        """Variables enregistrées pour le mois, sinon valeurs par défaut (mois complet)."""
        return self.db.get_variables(employee_id, annee, mois) or MonthlyVariables().to_dict()

    # ------------------------------------------------------------------ Génération
    def generate(self, employee: dict[str, Any], annee: int, mois: int,
                 variables: dict[str, Any] | None = None) -> Path:
        """Calcule, produit le PDF archivé dans Bulletins/Année/Mois/ et historise le bulletin."""
        variables = variables if variables is not None else self.variables_for(employee["id"], annee, mois)
        self.db.save_variables(employee["id"], annee, mois, variables)
        result = self.compute(employee, annee, mois, variables)
        output = paths.bulletins_dir(annee, mois) / payslip_filename(employee, annee, mois)
        PayslipPDF(self.db.get_company()).build(output, employee, result)
        self.db.save_payslip(employee, result, variables, str(output))
        return output

    def generate_batch(self, annee: int, mois: int) -> BatchReport:
        report = BatchReport([], [])
        for employee in self.db.list_employees(actifs_seulement=True):
            try:
                report.generated.append(self.generate(employee, annee, mois))
            except Exception as exc:  # un salarié en erreur ne bloque pas le lot
                report.errors.append(f"{employee['matricule']} {employee['nom']} : {exc}")
        return report

    def regenerate_pdf(self, payslip: dict[str, Any]) -> Path:
        """Reconstruit le PDF d'un bulletin historisé à partir de son instantané (sans recalcul)."""
        output = Path(payslip["pdf_path"]) if payslip.get("pdf_path") else (
            paths.bulletins_dir(payslip["annee"], payslip["mois"])
            / payslip_filename(payslip["employee_snapshot"], payslip["annee"], payslip["mois"])
        )
        PayslipPDF(self.db.get_company()).build(output, payslip["employee_snapshot"], payslip["result"])
        return output

    # ------------------------------------------------------------------ Journal
    def export_journal(self, annee: int, mois: int, output: Path | None = None) -> Path:
        payslips = self.db.list_payslips(annee, mois)
        if not payslips:
            raise ValueError("Aucun bulletin généré pour cette période : générez d'abord les bulletins.")
        output = output or paths.journaux_dir(annee) / f"Journal_de_paie_{annee}-{mois:02d}.xlsx"
        return export_journal(output, self.db.get_company(), payslips, annee, mois)
