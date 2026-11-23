"""Moteur de calcul de la paie algérienne.

Ce module est totalement indépendant de l'interface graphique et de la base de données :
il reçoit des structures de données simples et retourne un résultat détaillé.

Structure légale appliquée
--------------------------
1. Éléments soumis à cotisation (CNAS) et à l'IRG  -> constituent le « salaire de poste » :
   salaire de base proratisé, heures supplémentaires, IEP, indemnités de nuisance / danger /
   astreinte, PRI, PRC, primes cotisables (fixes ou exceptionnelles).
2. Retenue CNAS = taux salarial (9 %) x salaire de poste.
3. Éléments non cotisables mais imposables : panier, transport, primes imposables.
4. Salaire imposable = salaire de poste - retenue CNAS + éléments imposables non cotisables.
5. IRG selon le barème progressif mensuel, abattement de 40 % (min/max), exonération et
   lissage (30 000 - 35 000 DA ; régime handicapés/retraités 30 000 - 42 500 DA).
6. Éléments ni cotisables ni imposables : allocations familiales, salaire unique,
   indemnité de zone, frais de mission / remboursements, primes exonérées.
7. Autres retenues : acompte, prêt, opposition, mutuelle, autres.
8. Net à payer = total des gains - total des retenues.
"""

from __future__ import annotations

import json
import math
from calendar import monthrange
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

# Régimes des primes personnalisées
REGIME_COTISABLE = "cotisable"        # soumis CNAS + IRG
REGIME_IMPOSABLE = "imposable"        # soumis IRG uniquement
REGIME_EXONERE = "exonere"            # ni CNAS ni IRG
REGIMES = {
    REGIME_COTISABLE: "Cotisable et imposable (CNAS + IRG)",
    REGIME_IMPOSABLE: "Imposable uniquement (IRG)",
    REGIME_EXONERE: "Non cotisable, non imposable",
}

# Catégories de lignes de bulletin
CAT_COTISABLE = "cotisable"
CAT_IMPOSABLE = "imposable"
CAT_EXONERE = "exonere"
CAT_RETENUE_LEGALE = "retenue_legale"
CAT_RETENUE_AUTRE = "retenue_autre"


def r2(value: float) -> float:
    """Arrondi monétaire au centime (arrondi commercial, pas bancaire)."""
    return math.floor(abs(value) * 100 + 0.5) / 100 * (1 if value >= 0 else -1)


# --------------------------------------------------------------------------- #
# Configuration fiscale
# --------------------------------------------------------------------------- #
class TaxConfig:
    """Encapsule tax_config.json (barème IRG, taux CNAS, temps de travail, AF...)."""

    def __init__(self, data: dict[str, Any]):
        self.data = data
        self._validate()

    @classmethod
    def load(cls, path: str | Path) -> "TaxConfig":
        with open(path, encoding="utf-8") as handle:
            return cls(json.load(handle))

    def _validate(self) -> None:
        required = ["cnas", "irg", "temps_travail", "heures_supplementaires", "iep", "allocations_familiales"]
        missing = [key for key in required if key not in self.data]
        if missing:
            raise ValueError(f"Sections manquantes dans tax_config.json : {', '.join(missing)}")
        bareme = self.data["irg"].get("bareme_mensuel") or []
        if not bareme:
            raise ValueError("Le barème IRG mensuel est vide dans tax_config.json.")
        for tranche in bareme:
            if "de" not in tranche or "taux" not in tranche:
                raise ValueError("Chaque tranche IRG doit contenir les clés 'de', 'a' et 'taux'.")

    # Raccourcis lisibles
    @property
    def version(self) -> str:
        return self.data.get("version", "")

    @property
    def taux_cnas(self) -> float:
        return float(self.data["cnas"]["taux_salarial"])

    @property
    def taux_patronal(self) -> float:
        return float(self.data["cnas"].get("taux_patronal", 0.26))

    @property
    def jours_ouvrables(self) -> float:
        return float(self.data["temps_travail"]["jours_ouvrables_mois"])

    @property
    def heures_mensuelles(self) -> float:
        return float(self.data["temps_travail"]["heures_mensuelles"])

    @property
    def majorations_hs(self) -> tuple[float, float, float]:
        hs = self.data["heures_supplementaires"]
        return float(hs["majoration_1"]), float(hs["majoration_2"]), float(hs["majoration_3"])


# --------------------------------------------------------------------------- #
# Calcul de l'IRG (fonction pure, testable isolément)
# --------------------------------------------------------------------------- #
@dataclass
class IRGDetail:
    base_arrondie: float
    irg_bareme: float
    abattement: float
    irg_apres_abattement: float
    irg_final: float
    regime: str


def calcul_irg(imposable: float, config: TaxConfig, handicape_ou_retraite: bool = False) -> IRGDetail:
    """Calcule l'IRG mensuel sur salaire selon le barème de tax_config.json."""
    irg_cfg = config.data["irg"]
    arrondi = float(irg_cfg.get("arrondi_base_imposable", 10)) or 1
    base = math.floor(max(imposable, 0) / arrondi) * arrondi

    # 1. Barème progressif par tranches
    irg_bareme = 0.0
    for tranche in irg_cfg["bareme_mensuel"]:
        bas = float(tranche["de"])
        haut = float(tranche["a"]) if tranche.get("a") is not None else math.inf
        if base > bas:
            irg_bareme += (min(base, haut) - bas) * float(tranche["taux"])

    # 2. Abattement proportionnel plafonné
    ab_cfg = irg_cfg["abattement"]
    abattement = irg_bareme * float(ab_cfg["taux"])
    abattement = min(max(abattement, float(ab_cfg["minimum"])), float(ab_cfg["maximum"]))
    abattement = min(abattement, irg_bareme)
    irg_net = max(irg_bareme - abattement, 0.0)

    # 3. Exonération et lissage
    seuil = float(irg_cfg["seuil_exoneration"])
    lissage = irg_cfg["lissage_handicapes_retraites"] if handicape_ou_retraite else irg_cfg["lissage_standard"]
    regime = "Barème normal"
    if base <= seuil:
        irg_final = 0.0
        regime = "Exonéré (≤ {:,.0f} DA)".format(seuil).replace(",", " ")
    elif float(lissage["de"]) < base < float(lissage["a"]):
        irg_lisse = irg_net * float(lissage["coef_multiplicateur"]) - float(lissage["constante_soustraite"])
        irg_final = min(max(irg_lisse, 0.0), irg_net)
        regime = "Abattement dégressif" + (" (handicapé/retraité)" if handicape_ou_retraite else "")
    else:
        irg_final = irg_net

    return IRGDetail(
        base_arrondie=base,
        irg_bareme=r2(irg_bareme),
        abattement=r2(abattement),
        irg_apres_abattement=r2(irg_net),
        irg_final=r2(irg_final),
        regime=regime,
    )


# --------------------------------------------------------------------------- #
# Données d'entrée
# --------------------------------------------------------------------------- #
@dataclass
class PrimeFixe:
    libelle: str
    montant: float
    regime: str = REGIME_COTISABLE


@dataclass
class EmployeePayData:
    """Éléments permanents d'un salarié utiles au calcul."""

    salaire_base: float
    date_recrutement: date | None = None
    taux_iep: float | None = None            # taux par année (ex. 0.01). None -> valeur par défaut
    indemnite_nuisance: float = 0.0
    indemnite_danger: float = 0.0
    indemnite_astreinte: float = 0.0
    taux_pri: float = 0.0                     # en % du salaire de base (ex. 10 pour 10 %)
    taux_prc: float = 0.0
    panier_jour: float = 0.0                  # montant par jour travaillé
    transport_mensuel: float = 0.0
    indemnite_zone: float = 0.0
    mutuelle: float = 0.0
    nombre_enfants: int = 0
    marie: bool = False
    conjoint_sans_revenu: bool = False
    handicape_ou_retraite: bool = False
    beneficie_af: bool = True
    primes_fixes: list[PrimeFixe] = field(default_factory=list)


@dataclass
class MonthlyVariables:
    """Variables saisies pour le mois de paie."""

    jours_absence: float = 0.0
    heures_absence: float = 0.0
    jours_conge_paye: float = 0.0             # informatif : les congés payés ne réduisent pas le salaire
    heures_sup_1: float = 0.0                 # majoration 1 (50 % par défaut)
    heures_sup_2: float = 0.0                 # majoration 2 (75 %)
    heures_sup_3: float = 0.0                 # majoration 3 (100 %)
    taux_pri: float | None = None             # surcharge du taux PRI du mois (en %)
    taux_prc: float | None = None
    jours_panier: float | None = None         # None -> jours ouvrables - absences
    prime_exceptionnelle: float = 0.0         # cotisable et imposable
    libelle_prime_exceptionnelle: str = "Prime exceptionnelle"
    rappel: float = 0.0                       # rappel sur salaire (cotisable)
    frais_mission: float = 0.0                # remboursements sur justificatifs (exonérés)
    acompte: float = 0.0
    pret: float = 0.0
    opposition: float = 0.0
    autres_retenues: float = 0.0

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "MonthlyVariables":
        if not data:
            return cls()
        allowed = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in allowed})

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Résultat
# --------------------------------------------------------------------------- #
@dataclass
class PayLine:
    code: str
    libelle: str
    base: float | None = None
    taux: str = ""
    gain: float = 0.0
    retenue: float = 0.0
    categorie: str = CAT_COTISABLE


@dataclass
class PayslipResult:
    annee: int
    mois: int
    lignes: list[PayLine]
    salaire_base_contractuel: float
    salaire_base_mois: float
    anciennete_annees: int
    salaire_poste: float
    retenue_ss: float
    elements_imposables_non_cotisables: float
    salaire_imposable: float
    irg: IRGDetail
    elements_non_imposables: float
    autres_retenues: float
    total_gains: float
    total_retenues: float
    net_a_payer: float
    charges_patronales: float
    jours_travailles: float
    taux_horaire: float
    config_version: str

    @property
    def salaire_brut(self) -> float:
        """Brut = salaire de poste + éléments imposables non cotisables + éléments exonérés."""
        return r2(self.salaire_poste + self.elements_imposables_non_cotisables + self.elements_non_imposables)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["salaire_brut"] = self.salaire_brut
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PayslipResult":
        data = dict(data)
        data.pop("salaire_brut", None)
        data["lignes"] = [PayLine(**line) for line in data["lignes"]]
        data["irg"] = IRGDetail(**data["irg"])
        return cls(**data)


# --------------------------------------------------------------------------- #
# Moteur
# --------------------------------------------------------------------------- #
def anciennete(date_recrutement: date | None, annee: int, mois: int) -> int:
    """Nombre d'années complètes d'ancienneté au dernier jour du mois de paie."""
    if not date_recrutement:
        return 0
    fin = date(annee, mois, monthrange(annee, mois)[1])
    if date_recrutement > fin:
        return 0
    annees = fin.year - date_recrutement.year
    if (fin.month, fin.day) < (date_recrutement.month, date_recrutement.day):
        annees -= 1
    return max(annees, 0)


class PayrollEngine:
    def __init__(self, config: TaxConfig):
        self.config = config

    def compute(self, emp: EmployeePayData, var: MonthlyVariables, annee: int, mois: int) -> PayslipResult:
        cfg = self.config
        lignes: list[PayLine] = []
        jours_ref = cfg.jours_ouvrables
        heures_ref = cfg.heures_mensuelles
        base_contrat = max(emp.salaire_base, 0.0)
        taux_horaire = base_contrat / heures_ref if heures_ref else 0.0
        taux_jour = base_contrat / jours_ref if jours_ref else 0.0

        # ---------------- 1. Salaire de base proratisé ---------------- #
        jours_abs = min(max(var.jours_absence, 0.0), jours_ref)
        heures_abs = max(var.heures_absence, 0.0)
        lignes.append(PayLine("R100", "Salaire de base", base_contrat, f"{_fmt(jours_ref)} j", r2(base_contrat), 0, CAT_COTISABLE))
        retenue_jours = r2(min(jours_abs * taux_jour, base_contrat))
        retenue_heures = r2(min(heures_abs * taux_horaire, base_contrat - retenue_jours))
        if jours_abs:
            lignes.append(PayLine("R101", "Absences non rémunérées (jours)", r2(taux_jour), f"{_fmt(jours_abs)} j",
                                  0, retenue_jours, CAT_COTISABLE))
        if heures_abs:
            lignes.append(PayLine("R102", "Absences non rémunérées (heures)", r2(taux_horaire), f"{_fmt(heures_abs)} h",
                                  0, retenue_heures, CAT_COTISABLE))
        retenue_absence = r2(retenue_jours + retenue_heures)
        base_mois = r2(base_contrat - retenue_absence)
        ratio_presence = (base_mois / base_contrat) if base_contrat else 0.0
        jours_travailles = max(jours_ref - jours_abs - (heures_abs / (heures_ref / jours_ref) if heures_ref else 0), 0.0)
        if var.jours_conge_paye:
            lignes.append(PayLine("R103", "Congé payé (pour information)", None, f"{_fmt(var.jours_conge_paye)} j",
                                  0, 0, CAT_COTISABLE))

        cotisable = base_mois

        # ---------------- 2. Heures supplémentaires ---------------- #
        for idx, (heures, maj) in enumerate(zip(
            (var.heures_sup_1, var.heures_sup_2, var.heures_sup_3), cfg.majorations_hs), start=1
        ):
            if heures > 0:
                taux_hs = taux_horaire * (1 + maj)
                montant = r2(heures * taux_hs)
                lignes.append(PayLine(f"R11{idx}", f"Heures supplémentaires {int(round(maj * 100))} %",
                                      r2(taux_hs), f"{_fmt(heures)} h", montant, 0, CAT_COTISABLE))
                cotisable += montant

        if var.rappel:
            lignes.append(PayLine("R120", "Rappel sur salaire", None, "", r2(var.rappel), 0, CAT_COTISABLE))
            cotisable += r2(var.rappel)

        # ---------------- 3. IEP ---------------- #
        annees = anciennete(emp.date_recrutement, annee, mois)
        iep_cfg = cfg.data["iep"]
        taux_iep = emp.taux_iep if emp.taux_iep is not None else float(iep_cfg["taux_par_annee_defaut"])
        taux_iep_total = min(taux_iep * annees, float(iep_cfg["plafond_taux"]))
        if taux_iep_total > 0:
            montant = r2(base_mois * taux_iep_total)
            lignes.append(PayLine("R130", f"IEP ({annees} an{'s' if annees > 1 else ''})", base_mois,
                                  f"{_fmt(taux_iep_total * 100)} %", montant, 0, CAT_COTISABLE))
            cotisable += montant

        # ---------------- 4. Indemnités de nuisance / danger / astreinte ---------------- #
        for code, libelle, valeur in (
            ("R140", "Indemnité de nuisance", emp.indemnite_nuisance),
            ("R141", "Indemnité de danger", emp.indemnite_danger),
            ("R142", "Indemnité d'astreinte", emp.indemnite_astreinte),
        ):
            if valeur > 0:
                montant = r2(valeur * ratio_presence)
                lignes.append(PayLine(code, libelle, r2(valeur), _ratio_label(ratio_presence), montant, 0, CAT_COTISABLE))
                cotisable += montant

        # ---------------- 5. PRI / PRC ---------------- #
        for code, libelle, taux in (
            ("R150", "Prime de rendement individuel (PRI)", var.taux_pri if var.taux_pri is not None else emp.taux_pri),
            ("R151", "Prime de rendement collectif (PRC)", var.taux_prc if var.taux_prc is not None else emp.taux_prc),
        ):
            if taux and taux > 0:
                montant = r2(base_mois * taux / 100)
                lignes.append(PayLine(code, libelle, base_mois, f"{_fmt(taux)} %", montant, 0, CAT_COTISABLE))
                cotisable += montant

        # ---------------- 6. Primes fixes personnalisées & exceptionnelles ---------------- #
        imposable_non_cot = 0.0
        non_imposable = 0.0
        for i, prime in enumerate(emp.primes_fixes):
            if prime.montant <= 0:
                continue
            montant = r2(prime.montant)
            code = f"R16{i}" if i < 10 else f"R1{60 + i}"
            if prime.regime == REGIME_IMPOSABLE:
                lignes.append(PayLine(code, prime.libelle, None, "", montant, 0, CAT_IMPOSABLE))
                imposable_non_cot += montant
            elif prime.regime == REGIME_EXONERE:
                lignes.append(PayLine(code, prime.libelle, None, "", montant, 0, CAT_EXONERE))
                non_imposable += montant
            else:
                lignes.append(PayLine(code, prime.libelle, None, "", montant, 0, CAT_COTISABLE))
                cotisable += montant
        if var.prime_exceptionnelle > 0:
            montant = r2(var.prime_exceptionnelle)
            lignes.append(PayLine("R170", var.libelle_prime_exceptionnelle or "Prime exceptionnelle",
                                  None, "", montant, 0, CAT_COTISABLE))
            cotisable += montant

        salaire_poste = r2(cotisable)

        # ---------------- 7. Retenue CNAS ---------------- #
        retenue_ss = r2(salaire_poste * cfg.taux_cnas)
        lignes.append(PayLine("R300", "Retenue Sécurité Sociale (CNAS)", salaire_poste,
                              f"{_fmt(cfg.taux_cnas * 100)} %", 0, retenue_ss, CAT_RETENUE_LEGALE))

        # ---------------- 8. Éléments imposables non cotisables ---------------- #
        jours_panier = var.jours_panier if var.jours_panier is not None else jours_travailles
        if emp.panier_jour > 0 and jours_panier > 0:
            montant = r2(emp.panier_jour * jours_panier)
            lignes.append(PayLine("R200", "Indemnité de panier", r2(emp.panier_jour), f"{_fmt(jours_panier)} j",
                                  montant, 0, CAT_IMPOSABLE))
            imposable_non_cot += montant
        if emp.transport_mensuel > 0:
            montant = r2(emp.transport_mensuel * ratio_presence)
            lignes.append(PayLine("R201", "Indemnité de transport", r2(emp.transport_mensuel),
                                  _ratio_label(ratio_presence), montant, 0, CAT_IMPOSABLE))
            imposable_non_cot += montant

        imposable_non_cot = r2(imposable_non_cot)
        salaire_imposable = r2(salaire_poste - retenue_ss + imposable_non_cot)

        # ---------------- 9. IRG ---------------- #
        irg = calcul_irg(salaire_imposable, cfg, emp.handicape_ou_retraite)
        lignes.append(PayLine("R310", "Retenue IRG", irg.base_arrondie, irg.regime, 0, irg.irg_final, CAT_RETENUE_LEGALE))

        # ---------------- 10. Éléments non cotisables et non imposables ---------------- #
        af_cfg = cfg.data["allocations_familiales"]
        if emp.beneficie_af and emp.nombre_enfants > 0:
            if salaire_poste <= float(af_cfg["seuil_salaire_bas"]):
                n_maj = min(emp.nombre_enfants, int(af_cfg["nombre_max_enfants_taux_majore"]))
                n_std = emp.nombre_enfants - n_maj
                montant = n_maj * float(af_cfg["montant_enfant_salaire_bas"]) + n_std * float(af_cfg["montant_enfant_standard"])
            else:
                montant = emp.nombre_enfants * float(af_cfg["montant_enfant_standard"])
            montant = r2(montant)
            lignes.append(PayLine("R400", "Allocations familiales", None, f"{emp.nombre_enfants} enf.",
                                  montant, 0, CAT_EXONERE))
            non_imposable += montant
        if emp.beneficie_af and emp.marie and emp.conjoint_sans_revenu and float(af_cfg["salaire_unique"]) > 0:
            montant = r2(float(af_cfg["salaire_unique"]))
            lignes.append(PayLine("R401", "Salaire unique", None, "", montant, 0, CAT_EXONERE))
            non_imposable += montant
        if emp.indemnite_zone > 0:
            montant = r2(emp.indemnite_zone * ratio_presence)
            lignes.append(PayLine("R402", "Indemnité de zone géographique", r2(emp.indemnite_zone),
                                  _ratio_label(ratio_presence), montant, 0, CAT_EXONERE))
            non_imposable += montant
        if var.frais_mission > 0:
            montant = r2(var.frais_mission)
            lignes.append(PayLine("R403", "Frais de mission / remboursements", None, "", montant, 0, CAT_EXONERE))
            non_imposable += montant
        non_imposable = r2(non_imposable)

        # ---------------- 11. Autres retenues ---------------- #
        autres = 0.0
        for code, libelle, valeur in (
            ("R500", "Acompte sur salaire", var.acompte),
            ("R501", "Remboursement de prêt", var.pret),
            ("R502", "Opposition sur salaire", var.opposition),
            ("R503", "Mutuelle", emp.mutuelle),
            ("R504", "Autres retenues", var.autres_retenues),
        ):
            if valeur > 0:
                montant = r2(valeur)
                lignes.append(PayLine(code, libelle, None, "", 0, montant, CAT_RETENUE_AUTRE))
                autres += montant
        autres = r2(autres)

        total_gains = r2(sum(l.gain for l in lignes))
        total_retenues = r2(sum(l.retenue for l in lignes))
        net = r2(total_gains - total_retenues)

        return PayslipResult(
            annee=annee,
            mois=mois,
            lignes=lignes,
            salaire_base_contractuel=r2(base_contrat),
            salaire_base_mois=base_mois,
            anciennete_annees=annees,
            salaire_poste=salaire_poste,
            retenue_ss=retenue_ss,
            elements_imposables_non_cotisables=imposable_non_cot,
            salaire_imposable=salaire_imposable,
            irg=irg,
            elements_non_imposables=non_imposable,
            autres_retenues=autres,
            total_gains=total_gains,
            total_retenues=total_retenues,
            net_a_payer=net,
            charges_patronales=r2(salaire_poste * cfg.taux_patronal),
            jours_travailles=r2(jours_travailles),
            taux_horaire=r2(taux_horaire),
            config_version=cfg.version,
        )


def _fmt(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.2f}".rstrip("0").replace(".", ",")


def _ratio_label(ratio: float) -> str:
    return "" if ratio >= 0.9999 else f"{_fmt(round(ratio * 100, 2))} %"
