"""Génération du bulletin de paie au format PDF (ReportLab, mise en page vectorielle A4)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.utils import ImageReader

from .payroll_engine import CAT_EXONERE, CAT_IMPOSABLE, CAT_RETENUE_AUTRE, PayslipResult
from .utils import fmt_money, montant_en_lettres, periode_label

PRIMARY = colors.HexColor("#1F4E79")
LIGHT = colors.HexColor("#DCE6F1")
SECTION = colors.HexColor("#F2F2F2")
NET_BG = colors.HexColor("#E2EFDA")

PAGE_W, PAGE_H = A4
MARGIN = 12 * mm
FOOTER_H = 15 * mm


def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=8, leading=10)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=7, leading=8.5),
        "bold": ParagraphStyle("bold", parent=base, fontName="Helvetica-Bold"),
        "company": ParagraphStyle("company", parent=base, fontName="Helvetica-Bold", fontSize=12, leading=14,
                                  textColor=PRIMARY),
        "title": ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=14, leading=17,
                                alignment=TA_CENTER, textColor=colors.white),
        "subtitle": ParagraphStyle("subtitle", parent=base, fontSize=9, alignment=TA_CENTER, textColor=colors.white),
        "right": ParagraphStyle("right", parent=base, alignment=TA_RIGHT),
        "left": ParagraphStyle("left", parent=base, alignment=TA_LEFT),
        "center": ParagraphStyle("center", parent=base, alignment=TA_CENTER),
    }


def _esc(text: Any) -> str:
    return (str(text or "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _image(path: str, max_w: float, max_h: float) -> Image | None:
    if not path or not Path(path).exists():
        return None
    try:
        reader = ImageReader(path)
        w, h = reader.getSize()
    except Exception:
        return None
    ratio = min(max_w / w, max_h / h)
    return Image(path, width=w * ratio, height=h * ratio)


class PayslipPDF:
    def __init__(self, company: dict[str, Any]):
        self.company = company
        self.st = _styles()

    # ------------------------------------------------------------------ En-tête
    def _header(self, result: PayslipResult) -> list:
        c, st = self.company, self.st
        forme = f" {_esc(c.get('forme_juridique'))}" if c.get("forme_juridique") else ""
        adresse = ", ".join(x for x in [c.get("adresse"), c.get("code_postal"), c.get("ville"), c.get("wilaya")] if x)
        ident = []
        for label, key in (("N° Employeur CNAS", "cnas_employeur"), ("NIF", "nif"), ("NIS", "nis"),
                           ("Art. Imposition", "article_imposition"), ("RC", "registre_commerce")):
            if c.get(key):
                ident.append(f"<b>{label} :</b> {_esc(c[key])}")
        company_block = [
            Paragraph(f"{_esc(c.get('raison_sociale') or 'Raison sociale non renseignée')}{forme}", st["company"]),
            Paragraph(_esc(adresse), st["base"]),
            Paragraph(" &nbsp;|&nbsp; ".join(ident[:3]), st["small"]),
            Paragraph(" &nbsp;|&nbsp; ".join(ident[3:]), st["small"]),
        ]
        logo = _image(c.get("logo_path", ""), 32 * mm, 22 * mm)
        title_box = Table(
            [[Paragraph("BULLETIN DE PAIE", st["title"])],
             [Paragraph(f"Période : {periode_label(result.annee, result.mois)}", st["subtitle"])]],
            colWidths=[55 * mm],
        )
        title_box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), PRIMARY),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        width = PAGE_W - 2 * MARGIN
        cols = [34 * mm, width - 34 * mm - 57 * mm, 57 * mm] if logo else [0.1, width - 57 * mm - 0.1, 57 * mm]
        header = Table([[logo or "", company_block, title_box]], colWidths=cols)
        header.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (2, 0), (2, 0), "RIGHT"),
            ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ("LINEBELOW", (0, 0), (-1, 0), 1.2, PRIMARY),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        return [header, Spacer(1, 3 * mm)]

    # ------------------------------------------------------------------ Identité salarié
    def _employee_block(self, emp: dict[str, Any], result: PayslipResult) -> list:
        st = self.st

        def cell(label: str, value: Any) -> Paragraph:
            return Paragraph(f"<font color='#555555'>{label}</font><br/><b>{_esc(value) or '-'}</b>", st["base"])

        enfants = int(emp.get("nombre_enfants") or 0)
        situation = f"{emp.get('situation_familiale', '')}" + (f" - {enfants} enfant(s)" if enfants else "")
        paiement = emp.get("mode_paiement", "")
        if emp.get("rib") and paiement in ("Virement bancaire", "Virement CCP"):
            paiement += f" - {emp.get('banque', '')} {emp['rib']}".rstrip()
        cat = " / ".join(x for x in [emp.get("categorie"), emp.get("echelon")] if x)
        data = [
            [cell("Matricule", emp.get("matricule")), cell("Nom et prénom", f"{emp.get('nom', '')} {emp.get('prenom', '')}"),
             cell("N° Sécurité Sociale", emp.get("numero_ss")), cell("Date de naissance", emp.get("date_naissance"))],
            [cell("Fonction", emp.get("fonction")), cell("Département / Service", emp.get("departement")),
             cell("Catégorie / Échelon", cat), cell("Date de recrutement", emp.get("date_recrutement"))],
            [cell("Type de contrat", emp.get("type_contrat")), cell("Situation familiale", situation),
             cell("Ancienneté", f"{result.anciennete_annees} an(s)"), cell("Jours travaillés", f"{result.jours_travailles:g}")],
            [cell("Adresse", emp.get("adresse")), "", cell("Mode de paiement", paiement), ""],
        ]
        width = PAGE_W - 2 * MARGIN
        table = Table(data, colWidths=[width * 0.20, width * 0.32, width * 0.26, width * 0.22])
        table.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.8, PRIMARY),
            ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#B4C6E7")),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAFCFF")),
            ("SPAN", (0, 3), (1, 3)), ("SPAN", (2, 3), (3, 3)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        return [table, Spacer(1, 3 * mm)]

    # ------------------------------------------------------------------ Corps du bulletin
    def _lines_table(self, result: PayslipResult) -> list:
        st = self.st
        head = ["Code", "Désignation", "Base", "Nombre / Taux", "Gains", "Retenues"]
        rows: list[list[Any]] = [head]
        section_rows: list[int] = []
        subtotal_rows: list[int] = []

        def add_section(title: str) -> None:
            section_rows.append(len(rows))
            rows.append(["", Paragraph(f"<b>{title}</b>", st["base"]), "", "", "", ""])

        def add_line(line) -> None:
            rows.append([
                line.code, Paragraph(_esc(line.libelle), st["base"]),
                fmt_money(line.base) if line.base not in (None, 0) else "",
                Paragraph(_esc(line.taux), st["center"]) if line.taux else "",
                fmt_money(line.gain) if line.gain else "",
                fmt_money(line.retenue) if line.retenue else "",
            ])

        def add_subtotal(label: str, value: float, retenue: bool = False) -> None:
            subtotal_rows.append(len(rows))
            rows.append(["", Paragraph(f"<b>{label}</b>", st["base"]), "", "",
                         "" if retenue else fmt_money(value), fmt_money(value) if retenue else ""])

        groups = [
            ("ÉLÉMENTS SOUMIS À COTISATION ET À L'IRG", lambda l: l.categorie == "cotisable"),
            ("RETENUE SÉCURITÉ SOCIALE", lambda l: l.code == "R300"),
            ("ÉLÉMENTS NON COTISABLES - IMPOSABLES", lambda l: l.categorie == CAT_IMPOSABLE),
            ("RETENUE IRG", lambda l: l.code == "R310"),
            ("ÉLÉMENTS NON COTISABLES - NON IMPOSABLES", lambda l: l.categorie == CAT_EXONERE),
            ("AUTRES RETENUES", lambda l: l.categorie == CAT_RETENUE_AUTRE),
        ]
        for title, predicate in groups:
            selected = [ln for ln in result.lignes if predicate(ln)]
            if not selected:
                continue
            add_section(title)
            for line in selected:
                add_line(line)
            if title.startswith("ÉLÉMENTS SOUMIS"):
                add_subtotal("Salaire de poste (assiette de cotisation)", result.salaire_poste)
            elif title.startswith("ÉLÉMENTS NON COTISABLES - IMPOSABLES"):
                add_subtotal("Salaire imposable", result.salaire_imposable)

        rows.append(["", Paragraph("<b>TOTAUX</b>", st["base"]), "", "",
                     fmt_money(result.total_gains), fmt_money(result.total_retenues)])

        width = PAGE_W - 2 * MARGIN
        widths = [13 * mm, width - 13 * mm - 27 * mm - 27 * mm - 27 * mm - 27 * mm, 27 * mm, 27 * mm, 27 * mm, 27 * mm]
        table = Table(rows, colWidths=widths, repeatRows=1)
        style = [
            ("FONT", (0, 0), (-1, -1), "Helvetica", 8),
            ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
            ("ALIGN", (0, 0), (-1, 0), "CENTER"),
            ("ALIGN", (2, 1), (2, -1), "RIGHT"),
            ("ALIGN", (4, 1), (5, -1), "RIGHT"),
            ("ALIGN", (0, 1), (0, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BOX", (0, 0), (-1, -1), 0.8, PRIMARY),
            ("LINEBEFORE", (1, 0), (-1, -1), 0.4, colors.HexColor("#8EA9DB")),
            ("LINEBELOW", (0, 0), (-1, -1), 0.2, colors.HexColor("#D9D9D9")),
            ("TOPPADDING", (0, 0), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6),
            ("BACKGROUND", (0, -1), (-1, -1), LIGHT),
            ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 8.5),
            ("LINEABOVE", (0, -1), (-1, -1), 1, PRIMARY),
        ]
        for idx in section_rows:
            style += [("BACKGROUND", (0, idx), (-1, idx), SECTION), ("SPAN", (1, idx), (3, idx))]
        for idx in subtotal_rows:
            style += [("BACKGROUND", (0, idx), (-1, idx), LIGHT), ("FONT", (0, idx), (-1, idx), "Helvetica-Bold", 8)]
        table.setStyle(TableStyle(style))
        return [table, Spacer(1, 3 * mm)]

    # ------------------------------------------------------------------ Récapitulatif
    def _summary(self, result: PayslipResult) -> list:
        st = self.st
        labels = ["Salaire de poste", "Salaire brut", "Retenue SS (CNAS)", "Salaire imposable", "Retenue IRG", "NET À PAYER"]
        values = [result.salaire_poste, result.salaire_brut, result.retenue_ss, result.salaire_imposable,
                  result.irg.irg_final, result.net_a_payer]
        width = PAGE_W - 2 * MARGIN
        table = Table(
            [[Paragraph(f"<b>{l}</b>", st["center"]) for l in labels],
             [Paragraph(f"<b>{fmt_money(v)}</b>", st["center"]) for v in values]],
            colWidths=[width / 6] * 6,
        )
        table.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.8, PRIMARY),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#8EA9DB")),
            ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
            ("BACKGROUND", (5, 0), (5, -1), NET_BG),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        words = Paragraph(
            f"Arrêté le présent bulletin à la somme nette de : <b>{_esc(montant_en_lettres(result.net_a_payer))}</b>",
            st["base"],
        )
        info = Paragraph(
            f"<font color='#555555'>Charges patronales CNAS ({self._taux_patronal(result)}) : "
            f"{fmt_money(result.charges_patronales)} DA &nbsp;|&nbsp; Taux horaire : {fmt_money(result.taux_horaire)} DA "
            f"&nbsp;|&nbsp; Barème : {_esc(result.config_version)}</font>",
            st["small"],
        )
        return [table, Spacer(1, 2 * mm), words, Spacer(1, 1 * mm), info, Spacer(1, 3 * mm)]

    @staticmethod
    def _taux_patronal(result: PayslipResult) -> str:
        if not result.salaire_poste:
            return "-"
        return f"{round(result.charges_patronales / result.salaire_poste * 100, 2):g} %"

    # ------------------------------------------------------------------ Signatures
    def _signatures(self) -> list:
        c, st = self.company, self.st
        cachet = _image(c.get("cachet_path", ""), 36 * mm, 16 * mm) if c.get("afficher_cachet") else None
        signataire = f"{_esc(c.get('fonction_signataire') or 'L’employeur')}"
        if c.get("signataire"):
            signataire += f"<br/>{_esc(c['signataire'])}"
        width = PAGE_W - 2 * MARGIN
        table = Table(
            [[Paragraph("<b>Signature du salarié</b>", st["center"]),
              Paragraph(f"<b>Cachet et signature de l'employeur</b><br/>{signataire}", st["center"])],
             ["", cachet or ""]],
            colWidths=[width / 2, width / 2], rowHeights=[None, 17 * mm],
        )
        table.setStyle(TableStyle([
            ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 1), (-1, 1), "MIDDLE"),
            ("BOX", (0, 0), (0, -1), 0.4, colors.grey), ("BOX", (1, 0), (1, -1), 0.4, colors.grey),
        ]))
        return [KeepTogether([table])]

    # ------------------------------------------------------------------ Pied de page (sur chaque page)
    def _draw_footer(self, canvas, doc) -> None:
        c = self.company
        canvas.saveState()
        y = MARGIN + FOOTER_H - 4 * mm
        canvas.setStrokeColor(PRIMARY)
        canvas.setLineWidth(0.8)
        canvas.line(MARGIN, y + 3 * mm, PAGE_W - MARGIN, y + 3 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#333333"))
        mentions = (c.get("mentions_legales") or
                    "Bulletin de paie à conserver sans limitation de durée. "
                    "Établi conformément à la loi n° 90-11 du 21 avril 1990 relative aux relations de travail.")
        for i, line in enumerate(_wrap(mentions, canvas, PAGE_W - 2 * MARGIN, "Helvetica", 7)[:2]):
            canvas.drawCentredString(PAGE_W / 2, y - i * 3 * mm, line)
        contacts = " | ".join(x for x in [
            f"Tél : {c['telephone']}" if c.get("telephone") else "",
            f"Email : {c['email']}" if c.get("email") else "",
            f"Web : {c['site_web']}" if c.get("site_web") else "",
        ] if x)
        canvas.setFont("Helvetica-Bold", 7)
        canvas.setFillColor(PRIMARY)
        canvas.drawCentredString(PAGE_W / 2, MARGIN, contacts)
        canvas.setFont("Helvetica", 6.5)
        canvas.setFillColor(colors.grey)
        canvas.drawRightString(PAGE_W - MARGIN, MARGIN - 4 * mm, f"Page {doc.page}")
        canvas.restoreState()

    # ------------------------------------------------------------------ API publique
    def build(self, output: str | Path, employee: dict[str, Any], result: PayslipResult) -> Path:
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        doc = SimpleDocTemplate(
            str(output), pagesize=A4,
            leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN, bottomMargin=MARGIN + FOOTER_H,
            title=f"Bulletin de paie {employee.get('matricule')} - {periode_label(result.annee, result.mois)}",
            author=self.company.get("raison_sociale", ""),
        )
        story = (self._header(result) + self._employee_block(employee, result) + self._lines_table(result)
                 + self._summary(result) + self._signatures())
        doc.build(story, onFirstPage=self._draw_footer, onLaterPages=self._draw_footer)
        return output


def _wrap(text: str, canvas, max_width: float, font: str, size: float) -> list[str]:
    lines: list[str] = []
    for paragraph in str(text).splitlines() or [""]:
        current = ""
        for word in paragraph.split():
            candidate = f"{current} {word}".strip()
            if canvas.stringWidth(candidate, font, size) <= max_width:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        lines.append(current)
    return lines


def payslip_filename(employee: dict[str, Any], annee: int, mois: int) -> str:
    def clean(text: str) -> str:
        return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(text)).strip("_")

    return f"Bulletin_{clean(employee['matricule'])}_{clean(employee['nom'])}_{clean(employee['prenom'])}_{annee}-{mois:02d}.pdf"
