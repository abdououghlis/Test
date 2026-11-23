"""Fonctions utilitaires : formatage monétaire, dates, montant en lettres."""

from __future__ import annotations

from datetime import date, datetime

MOIS_FR = [
    "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
    "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre",
]

DATE_FORMAT = "%d/%m/%Y"


def fmt_money(value: float) -> str:
    """Formate un montant : 123456.7 -> '123 456,70'."""
    text = f"{value:,.2f}"
    return text.replace(",", " ").replace(".", ",")


def fmt_number(value: float, decimals: int = 2) -> str:
    if value == int(value) and decimals:
        return str(int(value))
    return f"{value:.{decimals}f}".replace(".", ",")


def parse_float(text: str | float | int | None, default: float = 0.0) -> float:
    """Convertit une saisie utilisateur ('12 500,50') en float. Retourne default si vide/invalide."""
    if text is None:
        return default
    if isinstance(text, (int, float)):
        return float(text)
    cleaned = str(text).strip().replace(" ", "").replace(" ", "").replace(",", ".")
    if not cleaned:
        return default
    try:
        return float(cleaned)
    except ValueError:
        return default


def parse_date(text: str) -> date | None:
    """Analyse une date JJ/MM/AAAA. Retourne None si vide ou invalide."""
    text = (text or "").strip()
    if not text:
        return None
    for fmt in (DATE_FORMAT, "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def is_valid_date(text: str) -> bool:
    return parse_date(text) is not None


def periode_label(year: int, month: int) -> str:
    return f"{MOIS_FR[month - 1]} {year}"


# --------------------------------------------------------------------------- #
# Conversion d'un montant en toutes lettres (français, dinars algériens)
# --------------------------------------------------------------------------- #
_UNITES = [
    "zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf",
    "dix", "onze", "douze", "treize", "quatorze", "quinze", "seize",
    "dix-sept", "dix-huit", "dix-neuf",
]
_DIZAINES = ["", "", "vingt", "trente", "quarante", "cinquante", "soixante"]


def _moins_de_cent(n: int) -> str:
    if n < 20:
        return _UNITES[n]
    dizaine, unite = divmod(n, 10)
    if dizaine in (7, 9):
        base = "soixante" if dizaine == 7 else "quatre-vingt"
        reste = 10 + unite
        if dizaine == 7 and unite == 1:
            return "soixante et onze"
        return f"{base}-{_UNITES[reste]}"
    if dizaine == 8:
        return "quatre-vingts" if unite == 0 else f"quatre-vingt-{_UNITES[unite]}"
    mot = _DIZAINES[dizaine]
    if unite == 0:
        return mot
    if unite == 1:
        return f"{mot} et un"
    return f"{mot}-{_UNITES[unite]}"


def _moins_de_mille(n: int) -> str:
    centaine, reste = divmod(n, 100)
    parts = []
    if centaine:
        if centaine == 1:
            parts.append("cent")
        else:
            parts.append(f"{_UNITES[centaine]} cent" + ("s" if reste == 0 else ""))
    if reste:
        parts.append(_moins_de_cent(reste))
    return " ".join(parts) if parts else "zéro"


def nombre_en_lettres(n: int) -> str:
    """Convertit un entier positif en lettres (règles orthographiques traditionnelles)."""
    if n == 0:
        return "zéro"
    if n < 0:
        return "moins " + nombre_en_lettres(-n)
    echelles = [(10**9, "milliard"), (10**6, "million"), (1000, "mille")]
    parts = []
    for valeur, nom in echelles:
        q, n = divmod(n, valeur)
        if q:
            if nom == "mille":
                if q == 1:
                    parts.append("mille")
                else:
                    mots = _moins_de_mille(q)
                    # « cent » et « vingt » restent invariables devant « mille »
                    if mots.endswith(("cents", "vingts")):
                        mots = mots[:-1]
                    parts.append(f"{mots} mille")
            else:
                parts.append(f"{_moins_de_mille(q)} {nom}" + ("s" if q > 1 else ""))
    if n:
        parts.append(_moins_de_mille(n))
    return " ".join(parts)


def montant_en_lettres(montant: float) -> str:
    """Ex. 45250.50 -> 'Quarante-cinq mille deux cent cinquante dinars et cinquante centimes'."""
    montant = round(abs(montant), 2)
    dinars = int(montant)
    centimes = int(round((montant - dinars) * 100))
    texte = f"{nombre_en_lettres(dinars)} dinar{'s' if dinars > 1 else ''} algérien{'s' if dinars > 1 else ''}"
    if centimes:
        texte += f" et {nombre_en_lettres(centimes)} centime{'s' if centimes > 1 else ''}"
    return texte[0].upper() + texte[1:]
