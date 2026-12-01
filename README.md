# PaieDZ — Logiciel de paie conforme à la réglementation algérienne

Application de bureau autonome (Python 3.11+, CustomTkinter, SQLite, ReportLab, openpyxl) qui produit des
bulletins de paie PDF conformes à la réglementation algérienne (CNAS 9 %, IRG barème LF 2022), un journal de paie
Excel, et s'exécute sous Windows comme un fichier `.exe` unique sans console.

## 1. Architecture

```
PaieDZ/
├── main.py                     # Point d'entrée (DPI Windows + lancement de l'interface)
├── tax_config.json             # Barème IRG, taux CNAS, AF, HS, IEP : modifiable à chaque Loi de Finances
├── requirements.txt
├── PaieDZ.spec                 # Spécification PyInstaller (one-file, windowed, icône, ressources)
├── build.bat                   # Compilation Windows en un clic (venv + tests + PyInstaller)
├── assets/
│   ├── icon.ico                # Icône de l'exécutable / de la fenêtre (Windows)
│   └── icon.png                # Icône de la fenêtre (Linux/macOS)
├── docs/
│   └── exemple_bulletin.pdf    # Exemple de bulletin généré
├── paie_dz/
│   ├── __init__.py             # Nom et version de l'application
│   ├── paths.py                # Ressources embarquées (sys._MEIPASS) et dossier de données
│   ├── utils.py                # Formatage DA, dates JJ/MM/AAAA, montant en lettres
│   ├── payroll_engine.py       # MOTEUR DE CALCUL — indépendant de l'interface
│   ├── database.py             # Accès SQLite : société, employés, primes, variables, bulletins
│   ├── pdf_generator.py        # Bulletin PDF A4 vectoriel (ReportLab)
│   ├── excel_export.py         # Journal de paie mensuel .xlsx (openpyxl)
│   ├── services.py             # Orchestration calcul + PDF + archivage + Excel
│   └── ui/
│       ├── app.py              # Fenêtre principale et onglets
│       ├── widgets.py          # Champs de formulaire typés, tableaux, boîtes de dialogue
│       ├── company_tab.py      # Onglet « Paramètres Société »
│       ├── employees_tab.py    # Onglet « Employés » + fiche employé (4 sous-onglets)
│       ├── payroll_tab.py      # Onglet « Génération de Paie » (prévisualisation temps réel, lot)
│       └── history_tab.py      # Onglet « Historique » (réouverture, régénération, suppression)
└── tests/
    └── test_payroll_engine.py  # Tests unitaires (IRG, CNAS, absences, AF, sérialisation…)
```

Les données de l'utilisateur sont stockées dans `Documents\PaieDZ\` (Windows) ou `~/PaieDZ` :

```
Documents\PaieDZ\
├── paie.db                    # Base SQLite
├── tax_config.json            # Copie modifiable (créée au premier lancement)
├── images\                    # Logo et cachet importés
├── Bulletins\2026\11-Novembre\Bulletin_0001_NOM_Prenom_2026-11.pdf
├── Journaux\2026\Journal_de_paie_2026-11.xlsx
└── erreurs.log                # Journal des erreurs inattendues (si besoin)
```

La variable d'environnement `PAIEDZ_DATA_DIR` permet de choisir un autre emplacement (ex. lecteur réseau).

## 2. Règles de calcul (`payroll_engine.py`)

| Étape | Règle |
|---|---|
| Salaire de base du mois | Base − (base / jours ouvrables × jours d'absence) − (taux horaire × heures d'absence). Les congés payés ne réduisent pas le salaire. |
| Heures supplémentaires | Taux horaire (base / 173,33 h) × (1 + majoration) ; majorations 50/75/100 % paramétrables. |
| IEP | Base du mois × taux par année × années d'ancienneté (plafond paramétrable) ; taux surchargeable par salarié. |
| Nuisance / danger / astreinte | Montant fixe proratisé selon la présence. |
| PRI / PRC | % du salaire de base du mois (taux de la fiche ou taux saisi pour le mois). |
| **Salaire de poste** | Somme des éléments ci‑dessus + primes cotisables + prime exceptionnelle + rappel. |
| Retenue CNAS | 9 % × salaire de poste. |
| Panier / transport | Imposables, non cotisables (panier par jour travaillé, transport proratisé). |
| **Salaire imposable** | Salaire de poste − CNAS + éléments imposables non cotisables. |
| IRG | Base arrondie à la dizaine inférieure, barème 0/23/27/30/33/35 %, abattement 40 % (min 1 000, max 1 500 DA), exonération ≤ 30 000 DA, lissage 30 000–35 000 DA : `IRG × 137/51 − 27 925/8` ; handicapés/retraités 30 000–42 500 DA : `IRG × 93/61 − 81 213/41`. |
| Non cotisables non imposables | Allocations familiales (600 DA/enfant pour les 5 premiers si salaire ≤ 15 000 DA, sinon 300 DA), salaire unique (800 DA), indemnité de zone, frais de mission, primes exonérées. |
| Autres retenues | Acompte, prêt, opposition, mutuelle, autres. |
| **Net à payer** | Total gains − total retenues. |

Tous les taux, seuils et constantes sont dans `tax_config.json`. Après une nouvelle Loi de Finances :
1. Onglet **Paramètres Société** → *Ouvrir tax_config.json* ;
2. modifier les tranches, taux ou constantes, puis enregistrer ;
3. cliquer sur *Recharger la configuration fiscale* (aucune recompilation nécessaire).

> Les montants par défaut (AF, salaire unique, taux IEP 1 %/an, 22 jours ouvrables, 173,33 h) reflètent la
> pratique courante. Ajustez-les selon votre convention collective, puis vérifiez les premiers bulletins
> avec votre comptable / la CNAS.

## 3. Tester le programme

```bat
cd PaieDZ
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

:: Tests unitaires du moteur de paie
python -m pytest -q

:: Lancer l'application
python main.py
```

Scénario de recette conseillé :
1. **Paramètres Société** : saisir la raison sociale, NIF, AI, RC, n° CNAS, importer le logo et le cachet, enregistrer.
2. **Employés** → *Nouvel employé* : identité, poste, contrat, salaire de base, primes (onglet *Primes fixes*).
3. **Génération de Paie** : choisir mois/année et salarié, saisir absences/heures sup./acompte ; la
   prévisualisation se met à jour en temps réel ; *Générer le bulletin PDF* (ouverture automatique).
4. *Générer en lot* : un bulletin par salarié actif, avec ses variables enregistrées.
5. *Exporter le journal de paie (Excel)* ; consulter l'onglet **Historique**.

## 4. Compiler en un seul `.exe` Windows

Méthode 1 — double‑cliquer sur **`build.bat`** (crée le venv, installe les dépendances, lance les tests puis compile).

Méthode 2 — commande PyInstaller manuelle (invite de commandes, venv activé, à la racine du projet) :

```bat
pyinstaller --noconfirm --clean --onefile --windowed ^
    --name PaieDZ ^
    --icon assets\icon.ico ^
    --add-data "tax_config.json;." ^
    --add-data "assets;assets" ^
    --collect-data customtkinter ^
    --hidden-import tkinter ^
    --hidden-import PIL._tkinter_finder ^
    --exclude-module pytest ^
    main.py
```

Méthode 3 — via le fichier spec (équivalent, multiplateforme) :

```bat
pyinstaller --noconfirm --clean PaieDZ.spec
```

Le fichier **`dist\PaieDZ.exe`** est autonome : copiez-le sur n'importe quel poste Windows 10/11 (Python non requis).
`--windowed` supprime la console noire ; `--add-data` embarque `tax_config.json` et les icônes, récupérés à
l'exécution via `sys._MEIPASS` (`paie_dz/paths.py`). Au premier lancement, `tax_config.json` est copié dans
`Documents\PaieDZ\` pour rester modifiable.

> Astuce : si un antivirus signale à tort l'exécutable (fréquent avec `--onefile`), compilez en mode dossier
> (remplacez `--onefile` par `--onedir`) ou signez l'exécutable.
