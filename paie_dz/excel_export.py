"""Export du journal de paie mensuel (état récapitulatif) au format Excel .xlsx."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .utils import periode_label

COLUMNS = [
    ("Matricule", 11, None),
    ("Nom et prénom", 28, None),
    ("Fonction", 22, None),
    ("N° SS", 16, None),
    ("Jours trav.", 10, "jours_travailles"),
    ("Salaire de base", 15, "salaire_base_mois"),
    ("Salaire de poste", 15, "salaire_poste"),
    ("Retenue SS 9%", 14, "retenue_ss"),
    ("Imposable non cot.", 15, "elements_imposables_non_cotisables"),
    ("Salaire imposable", 15, "salaire_imposable"),
    ("IRG", 13, "irg"),
    ("Non imposable", 14, "elements_non_imposables"),
    ("Salaire brut", 15, "salaire_brut"),
    ("Autres retenues", 14, "autres_retenues"),
    ("Net à payer", 15, "net_a_payer"),
    ("Charges patronales", 15, "charges_patronales"),
    ("Mode de paiement", 18, None),
    ("RIB / CCP", 26, None),
]

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
TOTAL_FILL = PatternFill("solid", fgColor="DCE6F1")
THIN = Side(style="thin", color="8EA9DB")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
MONEY = '#,##0.00'


def export_journal(path: str | Path, company: dict[str, Any], payslips: list[dict[str, Any]],
                   annee: int, mois: int) -> Path:
    """Crée le journal de paie. ``payslips`` provient de Database.list_payslips()."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = f"Journal {mois:02d}-{annee}"

    last_col = get_column_letter(len(COLUMNS))
    ws.merge_cells(f"A1:{last_col}1")
    ws["A1"] = f"{company.get('raison_sociale', '')} {company.get('forme_juridique', '')}".strip()
    ws["A1"].font = Font(bold=True, size=14, color="1F4E79")
    ws.merge_cells(f"A2:{last_col}2")
    ws["A2"] = (f"N° Employeur CNAS : {company.get('cnas_employeur', '')}   NIF : {company.get('nif', '')}   "
                f"AI : {company.get('article_imposition', '')}   RC : {company.get('registre_commerce', '')}")
    ws.merge_cells(f"A3:{last_col}3")
    ws["A3"] = f"JOURNAL DE PAIE - {periode_label(annee, mois).upper()}"
    ws["A3"].font = Font(bold=True, size=12)
    ws["A3"].alignment = Alignment(horizontal="center")

    header_row = 5
    for col, (title, width, _) in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=header_row, column=col, value=title)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.row_dimensions[header_row].height = 32

    row = header_row + 1
    for slip in payslips:
        emp = slip["employee_snapshot"]
        res = slip["result"]
        values: list[Any] = []
        for title, _, attr in COLUMNS:
            if title == "Matricule":
                values.append(emp.get("matricule"))
            elif title == "Nom et prénom":
                values.append(f"{emp.get('nom', '')} {emp.get('prenom', '')}")
            elif title == "Fonction":
                values.append(emp.get("fonction"))
            elif title == "N° SS":
                values.append(emp.get("numero_ss"))
            elif title == "Mode de paiement":
                values.append(emp.get("mode_paiement"))
            elif title == "RIB / CCP":
                values.append(emp.get("rib"))
            elif attr == "irg":
                values.append(res.irg.irg_final)
            else:
                values.append(getattr(res, attr))
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.border = BORDER
            if isinstance(value, float) and COLUMNS[col - 1][2] not in (None, "jours_travailles"):
                cell.number_format = MONEY
        row += 1

    first_data, last_data = header_row + 1, row - 1
    ws.cell(row=row, column=1, value="TOTAUX").font = Font(bold=True)
    ws.cell(row=row, column=2, value=f"{len(payslips)} salarié(s)").font = Font(bold=True)
    for col, (_, _, attr) in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=row, column=col)
        cell.fill = TOTAL_FILL
        cell.border = BORDER
        if attr and attr != "jours_travailles" and last_data >= first_data:
            letter = get_column_letter(col)
            cell.value = f"=SUM({letter}{first_data}:{letter}{last_data})"
            cell.number_format = MONEY
            cell.font = Font(bold=True)

    ws.freeze_panes = ws.cell(row=header_row + 1, column=3)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)
    return path
