"""Couche d'accès aux données SQLite : société, employés, variables mensuelles, bulletins."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from .payroll_engine import EmployeePayData, PrimeFixe, PayslipResult
from .utils import parse_date

COMPANY_FIELDS = [
    "raison_sociale", "forme_juridique", "adresse", "code_postal", "ville", "wilaya",
    "cnas_employeur", "nif", "nis", "article_imposition", "registre_commerce",
    "logo_path", "mentions_legales", "telephone", "email", "site_web",
    "cachet_path", "afficher_cachet", "signataire", "fonction_signataire",
]

EMPLOYEE_FIELDS = [
    "matricule", "nom", "prenom", "date_naissance", "lieu_naissance", "adresse",
    "fonction", "departement", "categorie", "echelon",
    "date_recrutement", "type_contrat", "date_fin_contrat",
    "situation_familiale", "nombre_enfants", "conjoint_sans_revenu",
    "numero_ss", "mode_paiement", "banque", "rib",
    "salaire_base", "taux_iep", "indemnite_nuisance", "indemnite_danger", "indemnite_astreinte",
    "taux_pri", "taux_prc", "panier_jour", "transport_mensuel", "indemnite_zone", "mutuelle",
    "handicape_retraite", "beneficie_af", "actif",
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS company (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    raison_sociale TEXT DEFAULT '', forme_juridique TEXT DEFAULT 'SARL',
    adresse TEXT DEFAULT '', code_postal TEXT DEFAULT '', ville TEXT DEFAULT '', wilaya TEXT DEFAULT '',
    cnas_employeur TEXT DEFAULT '', nif TEXT DEFAULT '', nis TEXT DEFAULT '',
    article_imposition TEXT DEFAULT '', registre_commerce TEXT DEFAULT '',
    logo_path TEXT DEFAULT '', mentions_legales TEXT DEFAULT '',
    telephone TEXT DEFAULT '', email TEXT DEFAULT '', site_web TEXT DEFAULT '',
    cachet_path TEXT DEFAULT '', afficher_cachet INTEGER DEFAULT 0,
    signataire TEXT DEFAULT '', fonction_signataire TEXT DEFAULT 'Le Gérant'
);

CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    matricule TEXT NOT NULL UNIQUE,
    nom TEXT NOT NULL, prenom TEXT NOT NULL,
    date_naissance TEXT DEFAULT '', lieu_naissance TEXT DEFAULT '', adresse TEXT DEFAULT '',
    fonction TEXT DEFAULT '', departement TEXT DEFAULT '', categorie TEXT DEFAULT '', echelon TEXT DEFAULT '',
    date_recrutement TEXT DEFAULT '', type_contrat TEXT DEFAULT 'CDI', date_fin_contrat TEXT DEFAULT '',
    situation_familiale TEXT DEFAULT 'Célibataire', nombre_enfants INTEGER DEFAULT 0,
    conjoint_sans_revenu INTEGER DEFAULT 0,
    numero_ss TEXT DEFAULT '', mode_paiement TEXT DEFAULT 'Virement bancaire',
    banque TEXT DEFAULT '', rib TEXT DEFAULT '',
    salaire_base REAL DEFAULT 0, taux_iep REAL,
    indemnite_nuisance REAL DEFAULT 0, indemnite_danger REAL DEFAULT 0, indemnite_astreinte REAL DEFAULT 0,
    taux_pri REAL DEFAULT 0, taux_prc REAL DEFAULT 0,
    panier_jour REAL DEFAULT 0, transport_mensuel REAL DEFAULT 0, indemnite_zone REAL DEFAULT 0,
    mutuelle REAL DEFAULT 0,
    handicape_retraite INTEGER DEFAULT 0, beneficie_af INTEGER DEFAULT 1, actif INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS employee_primes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    libelle TEXT NOT NULL, montant REAL NOT NULL DEFAULT 0, regime TEXT NOT NULL DEFAULT 'cotisable'
);

CREATE TABLE IF NOT EXISTS payroll_variables (
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    annee INTEGER NOT NULL, mois INTEGER NOT NULL,
    data TEXT NOT NULL,
    PRIMARY KEY (employee_id, annee, mois)
);

CREATE TABLE IF NOT EXISTS payslips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL,
    annee INTEGER NOT NULL, mois INTEGER NOT NULL,
    matricule TEXT NOT NULL, nom_complet TEXT NOT NULL,
    employee_snapshot TEXT NOT NULL, result TEXT NOT NULL, variables TEXT NOT NULL,
    net_a_payer REAL NOT NULL, pdf_path TEXT DEFAULT '', created_at TEXT NOT NULL,
    UNIQUE (employee_id, annee, mois)
);
"""


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self.conn.execute("INSERT OR IGNORE INTO company (id) VALUES (1)")
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------------ Société
    def get_company(self) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM company WHERE id = 1").fetchone()
        return dict(row)

    def save_company(self, data: dict[str, Any]) -> None:
        values = {k: data.get(k, "") for k in COMPANY_FIELDS}
        assignments = ", ".join(f"{k} = :{k}" for k in COMPANY_FIELDS)
        self.conn.execute(f"UPDATE company SET {assignments} WHERE id = 1", values)
        self.conn.commit()

    # ------------------------------------------------------------------ Employés
    def list_employees(self, actifs_seulement: bool = False, recherche: str = "") -> list[dict[str, Any]]:
        sql = "SELECT * FROM employees WHERE 1=1"
        params: list[Any] = []
        if actifs_seulement:
            sql += " AND actif = 1"
        if recherche:
            sql += " AND (matricule LIKE ? OR nom LIKE ? OR prenom LIKE ? OR fonction LIKE ? OR departement LIKE ?)"
            params += [f"%{recherche}%"] * 5
        sql += " ORDER BY nom, prenom"
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def get_employee(self, employee_id: int) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM employees WHERE id = ?", (employee_id,)).fetchone()
        return dict(row) if row else None

    def matricule_exists(self, matricule: str, exclude_id: int | None = None) -> bool:
        row = self.conn.execute(
            "SELECT id FROM employees WHERE matricule = ? AND id != ?", (matricule, exclude_id or -1)
        ).fetchone()
        return row is not None

    def save_employee(self, data: dict[str, Any], primes: list[dict[str, Any]], employee_id: int | None = None) -> int:
        values = {k: data.get(k) for k in EMPLOYEE_FIELDS}
        with self.conn:
            if employee_id:
                assignments = ", ".join(f"{k} = :{k}" for k in EMPLOYEE_FIELDS)
                self.conn.execute(f"UPDATE employees SET {assignments} WHERE id = :id", {**values, "id": employee_id})
            else:
                cols = ", ".join(EMPLOYEE_FIELDS)
                params = ", ".join(f":{k}" for k in EMPLOYEE_FIELDS)
                cur = self.conn.execute(f"INSERT INTO employees ({cols}) VALUES ({params})", values)
                employee_id = int(cur.lastrowid)
            self.conn.execute("DELETE FROM employee_primes WHERE employee_id = ?", (employee_id,))
            for prime in primes:
                self.conn.execute(
                    "INSERT INTO employee_primes (employee_id, libelle, montant, regime) VALUES (?, ?, ?, ?)",
                    (employee_id, prime["libelle"], float(prime["montant"]), prime["regime"]),
                )
        return employee_id

    def delete_employee(self, employee_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM employees WHERE id = ?", (employee_id,))

    def get_primes(self, employee_id: int) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT libelle, montant, regime FROM employee_primes WHERE employee_id = ? ORDER BY id", (employee_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def next_matricule(self) -> str:
        rows = self.conn.execute("SELECT matricule FROM employees").fetchall()
        numbers = [int(r[0]) for r in rows if str(r[0]).isdigit()]
        return f"{(max(numbers) + 1) if numbers else 1:04d}"

    def employee_pay_data(self, employee: dict[str, Any]) -> EmployeePayData:
        """Convertit un enregistrement employé en données d'entrée du moteur de paie."""
        primes = [PrimeFixe(p["libelle"], float(p["montant"]), p["regime"]) for p in self.get_primes(employee["id"])]
        taux_iep = employee.get("taux_iep")
        return EmployeePayData(
            salaire_base=float(employee.get("salaire_base") or 0),
            date_recrutement=parse_date(employee.get("date_recrutement") or ""),
            taux_iep=(float(taux_iep) / 100) if taux_iep is not None else None,
            indemnite_nuisance=float(employee.get("indemnite_nuisance") or 0),
            indemnite_danger=float(employee.get("indemnite_danger") or 0),
            indemnite_astreinte=float(employee.get("indemnite_astreinte") or 0),
            taux_pri=float(employee.get("taux_pri") or 0),
            taux_prc=float(employee.get("taux_prc") or 0),
            panier_jour=float(employee.get("panier_jour") or 0),
            transport_mensuel=float(employee.get("transport_mensuel") or 0),
            indemnite_zone=float(employee.get("indemnite_zone") or 0),
            mutuelle=float(employee.get("mutuelle") or 0),
            nombre_enfants=int(employee.get("nombre_enfants") or 0),
            marie=str(employee.get("situation_familiale", "")).lower().startswith("mari"),
            conjoint_sans_revenu=bool(employee.get("conjoint_sans_revenu")),
            handicape_ou_retraite=bool(employee.get("handicape_retraite")),
            beneficie_af=bool(employee.get("beneficie_af", 1)),
            primes_fixes=primes,
        )

    # ------------------------------------------------------------------ Variables mensuelles
    def get_variables(self, employee_id: int, annee: int, mois: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT data FROM payroll_variables WHERE employee_id = ? AND annee = ? AND mois = ?",
            (employee_id, annee, mois),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def save_variables(self, employee_id: int, annee: int, mois: int, data: dict[str, Any]) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO payroll_variables (employee_id, annee, mois, data) VALUES (?, ?, ?, ?)",
                (employee_id, annee, mois, json.dumps(data, ensure_ascii=False)),
            )

    # ------------------------------------------------------------------ Bulletins
    def save_payslip(self, employee: dict[str, Any], result: PayslipResult, variables: dict[str, Any],
                     pdf_path: str) -> int:
        snapshot = {**employee, "primes": self.get_primes(employee["id"])}
        with self.conn:
            cur = self.conn.execute(
                """INSERT INTO payslips (employee_id, annee, mois, matricule, nom_complet, employee_snapshot,
                                         result, variables, net_a_payer, pdf_path, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (employee_id, annee, mois) DO UPDATE SET
                       matricule = excluded.matricule, nom_complet = excluded.nom_complet,
                       employee_snapshot = excluded.employee_snapshot, result = excluded.result,
                       variables = excluded.variables, net_a_payer = excluded.net_a_payer,
                       pdf_path = excluded.pdf_path, created_at = excluded.created_at""",
                (
                    employee["id"], result.annee, result.mois, employee["matricule"],
                    f"{employee['nom']} {employee['prenom']}",
                    json.dumps(snapshot, ensure_ascii=False), json.dumps(result.to_dict(), ensure_ascii=False),
                    json.dumps(variables, ensure_ascii=False), result.net_a_payer, pdf_path,
                    datetime.now().strftime("%d/%m/%Y %H:%M"),
                ),
            )
        return int(cur.lastrowid)

    def list_payslips(self, annee: int | None = None, mois: int | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM payslips WHERE 1=1"
        params: list[Any] = []
        if annee:
            sql += " AND annee = ?"
            params.append(annee)
        if mois:
            sql += " AND mois = ?"
            params.append(mois)
        sql += " ORDER BY annee DESC, mois DESC, nom_complet"
        rows = []
        for r in self.conn.execute(sql, params).fetchall():
            item = dict(r)
            item["employee_snapshot"] = json.loads(item["employee_snapshot"])
            item["result"] = PayslipResult.from_dict(json.loads(item["result"]))
            item["variables"] = json.loads(item["variables"])
            rows.append(item)
        return rows

    def delete_payslip(self, payslip_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM payslips WHERE id = ?", (payslip_id,))

    def payslip_years(self) -> list[int]:
        return [r[0] for r in self.conn.execute("SELECT DISTINCT annee FROM payslips ORDER BY annee DESC")]
