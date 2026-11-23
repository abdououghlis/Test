"""Tests unitaires du moteur de paie (exécuter : python -m pytest -q)."""

from datetime import date
from pathlib import Path

import pytest

from paie_dz.payroll_engine import (
    REGIME_EXONERE,
    REGIME_IMPOSABLE,
    EmployeePayData,
    MonthlyVariables,
    PayrollEngine,
    PayslipResult,
    PrimeFixe,
    TaxConfig,
    anciennete,
    calcul_irg,
)
from paie_dz.utils import montant_en_lettres

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def config() -> TaxConfig:
    return TaxConfig.load(ROOT / "tax_config.json")


@pytest.mark.parametrize(
    "imposable, attendu",
    [
        (18000, 0.0),        # sous la première tranche
        (30000, 0.0),        # exonération totale
        (32000, 957.84),     # abattement dégressif : 1656 x 137/51 - 27925/8
        (35000, 2070.0),     # sortie du lissage : barème normal
        (40000, 3100.0),     # 4600 - 1500
        (60000, 8500.0),     # 4600 + 5400 = 10000 - 1500
        (100000, 19900.0),   # 4600 + 10800 + 6000 - 1500 (abattement plafonné)
    ],
)
def test_irg_bareme(config, imposable, attendu):
    assert calcul_irg(imposable, config).irg_final == pytest.approx(attendu, abs=0.02)


def test_irg_arrondi_dizaine(config):
    assert calcul_irg(40009.99, config).base_arrondie == 40000


def test_irg_continuite_lissage(config):
    """Le lissage ne doit créer aucun saut à 35 000 DA."""
    avant = calcul_irg(34990, config).irg_final
    apres = calcul_irg(35000, config).irg_final
    assert abs(apres - avant) < 30


def test_irg_handicape_retraite(config):
    normal = calcul_irg(40000, config).irg_final
    special = calcul_irg(40000, config, handicape_ou_retraite=True).irg_final
    assert special < normal
    assert special == pytest.approx(3100 * 93 / 61 - 81213 / 41, abs=0.02)
    assert calcul_irg(45000, config, True).irg_final == calcul_irg(45000, config).irg_final


def test_anciennete():
    assert anciennete(date(2020, 3, 15), 2025, 3) == 5
    assert anciennete(date(2020, 4, 1), 2025, 3) == 4
    assert anciennete(None, 2025, 3) == 0
    assert anciennete(date(2026, 1, 1), 2025, 3) == 0


def test_bulletin_complet(config):
    emp = EmployeePayData(
        salaire_base=50000,
        date_recrutement=date(2015, 1, 1),
        taux_iep=0.01,
        indemnite_nuisance=2000,
        taux_pri=10,
        panier_jour=200,
        transport_mensuel=3000,
        indemnite_zone=1500,
        nombre_enfants=2,
        marie=True,
        conjoint_sans_revenu=True,
        primes_fixes=[PrimeFixe("Prime de caisse", 1000, REGIME_IMPOSABLE), PrimeFixe("Prime Aïd", 500, REGIME_EXONERE)],
    )
    var = MonthlyVariables(heures_sup_1=4, acompte=5000)
    res = PayrollEngine(config).compute(emp, var, 2025, 6)

    taux_h = 50000 / 173.33
    hs = round(4 * taux_h * 1.5, 2)
    iep = 50000 * 0.10
    pri = 5000
    poste = round(50000 + hs + iep + 2000 + pri, 2)
    assert res.anciennete_annees == 10
    assert res.salaire_poste == pytest.approx(poste, abs=0.01)
    assert res.retenue_ss == pytest.approx(round(poste * 0.09, 2), abs=0.01)
    imposable = poste - res.retenue_ss + 22 * 200 + 3000 + 1000
    assert res.salaire_imposable == pytest.approx(imposable, abs=0.02)
    assert res.irg.irg_final == calcul_irg(res.salaire_imposable, config).irg_final
    assert res.elements_non_imposables == pytest.approx(600 + 800 + 1500 + 500)
    attendu_net = res.salaire_brut - res.retenue_ss - res.irg.irg_final - 5000
    assert res.net_a_payer == pytest.approx(attendu_net, abs=0.02)
    assert res.net_a_payer == pytest.approx(res.total_gains - res.total_retenues, abs=0.001)


def test_absences_proratisation(config):
    emp = EmployeePayData(salaire_base=44000, transport_mensuel=2200)
    res = PayrollEngine(config).compute(emp, MonthlyVariables(jours_absence=2), 2025, 1)
    assert res.salaire_base_mois == pytest.approx(40000)
    assert res.salaire_poste == pytest.approx(40000)
    transport = next(l for l in res.lignes if l.code == "R201")
    assert transport.gain == pytest.approx(2000)


def test_allocations_salaire_bas(config):
    emp = EmployeePayData(salaire_base=14000, nombre_enfants=7)
    res = PayrollEngine(config).compute(emp, MonthlyVariables(), 2025, 1)
    af = next(l for l in res.lignes if l.code == "R400")
    assert af.gain == 5 * 600 + 2 * 300


def test_serialisation(config):
    emp = EmployeePayData(salaire_base=60000, panier_jour=150)
    res = PayrollEngine(config).compute(emp, MonthlyVariables(), 2025, 2)
    clone = PayslipResult.from_dict(res.to_dict())
    assert clone.net_a_payer == res.net_a_payer
    assert len(clone.lignes) == len(res.lignes)


def test_montant_en_lettres():
    assert montant_en_lettres(1) == "Un dinar algérien"
    assert montant_en_lettres(200000) == "Deux cent mille dinars algériens"
    assert montant_en_lettres(80000) == "Quatre-vingt mille dinars algériens"
    assert montant_en_lettres(45271.5) == (
        "Quarante-cinq mille deux cent soixante et onze dinars algériens et cinquante centimes"
    )
