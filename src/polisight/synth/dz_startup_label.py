"""Synthetic data for the `dz_startup_label` study pack.

Writes four workbooks with the structure of the real sources and their known
defects (docs/SPEC.md, section 10.3): ghost columns, bilingual headers, coded
values, shifted rows, duplicated keys, a two-level header read by position,
ambiguous zeros, names that differ between sources.

Every name, number and text is invented from word lists and a seeded random
generator. No real firm or person is described. Column headers that the thesis
scripts name are used as they are; the others are placeholders until the real
header templates are available (docs/SPEC.md, Q1).

A structure is planted (five latent profiles, a few units that accumulate
instruments, extreme growth pairs, a topic whose share rises by cohort) and
returned as the planted truth, so that tests can check that it is recovered.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from openpyxl import Workbook

FILE_B1 = "Copie_de_listes_labellisés_startupsinnovincub_version_4.xlsx"
FILE_B2 = "statistique_ministère.xlsx"
FILE_B3 = "Copie_de_point_de_situation_actualisé_Clean.xlsx"
FILE_B4 = "STARTUPS_1.xlsx"

H_YEAR = "année"
H_LABEL = "numero de label"
H_NAME = "Dénomination commerciale / الاسم التجاري"
H_DESC = "Description courte du projet/ شرح مختصر للمشروع"
H_SECTOR = "Secteur d'activité / مجال العمل"
H_STAGE = "Avancement du projet / مدى تقدم المشروع"
H_STAFF = "Nombre d'employés / عدد العمال"
H_CREATED = "Date de création / تاريخ الانشاء"
H_GENDER = "Genre / الجنس"
H_WILAYA = "Wilaya / الولاية"
H_FORM = "Forme juridique/ الشكل القانوني"
H_QUALIF = (
    "Les qualifications scientifiques et techniques des fondateurs / "
    "المؤهلات العلمية والفنية للمؤسسين"
)

COHORTS = [2021, 2022, 2023, 2024, 2025, 2026]
COHORT_WEIGHTS = np.array([300, 205, 181, 174, 187, 91], dtype=float)

# (name, numeric code) of provinces. The last four are absent from the region table.
WILAYAS = [
    ("Alger", 16), ("Blida", 9), ("Boumerdes", 35), ("Tipaza", 42), ("Tizi Ouzou", 15),
    ("Béjaïa", 6), ("Oran", 31), ("Tlemcen", 13), ("Mostaganem", 27), ("Chlef", 2),
    ("Constantine", 25), ("Annaba", 23), ("Sétif", 19), ("Batna", 5), ("Jijel", 18),
    ("M'Sila", 28), ("Djelfa", 17), ("Tiaret", 14), ("Laghouat", 3),
    ("Ouargla", 30), ("Ghardaïa", 47), ("Adrar", 1), ("Biskra", 7),
]

SECTORS = [
    "E-services", "E-commerce", "Tourisme/voyage", "Jeux/loisir", "Cloud/Saas",
    "Intelligence Artificielle", "Big data", "Cybersecurity", "IOT (internet des objets)",
    "Réalité augmentée/virtuelle", "Smart City", "Fintech", "E-learning/ Edtech", "Education",
    "E-health (santé)", "Pharma", "Biotechnologie", "Logistique et transport",
    "Agritech (agriculture de précision)", "Food tech", "AquaTech", "Energies renouvelables",
    "Energie", "Oil&Gaz", "Oil and Gaz", "Economie circulaire (greentech)",
    "Electronique & Composants", "Electronique", "Legaltech", "Govtech (e-administration)",
    "Economie sociale et solidaire.", "Autre",
]
# Sector weights by latent profile: indices into SECTORS that the profile favours.
PROFILE_SECTORS = [
    [0, 1, 11, 4],          # P0 capital-city digital services
    [0, 1, 2, 12, 17],      # P1 early projects, mixed
    [18, 19, 21, 25, 26],   # P2 regional industry and agritech
    [4, 5, 6, 11, 14],      # P3 established tech firms
    [5, 6, 4, 8],           # P4 recent AI-oriented entrants
]
STAGES = [
    "Concept/Idée", "Prototype en développement", "Prototype prêt", "Produit prêt",
    "Produit sur le marché",
]
STAGE_VARIANTS = {"Concept/Idée": "Concept/idée", "Prototype prêt": "Prototype prét",
                  "Produit prêt": "Produit prét"}
PROFILE_STAGE = [
    [0.02, 0.08, 0.15, 0.30, 0.45],
    [0.25, 0.40, 0.20, 0.10, 0.05],
    [0.05, 0.15, 0.25, 0.30, 0.25],
    [0.00, 0.03, 0.07, 0.25, 0.65],
    [0.10, 0.25, 0.25, 0.25, 0.15],
]
FORMS = ["Entreprise individuelle (personne physique)", "EURL", "SARL", "SPASU", "SPAS", "SPA"]
PROFILE_FORM = [
    [0.10, 0.35, 0.35, 0.08, 0.07, 0.05],
    [0.45, 0.30, 0.20, 0.03, 0.01, 0.01],
    [0.20, 0.30, 0.40, 0.04, 0.03, 0.03],
    [0.02, 0.18, 0.45, 0.10, 0.10, 0.15],
    [0.15, 0.35, 0.25, 0.15, 0.07, 0.03],
]
GENDER_SPELLINGS = {
    "homme": ["Homme", "homme", "HOMME ", "Homme "],
    "femme": ["Femme", "femme", "Femme "],
    "mixte": ["Mixte", "Homme et Femme", "mixte"],
}

SYLLABLES = ["nov", "tech", "al", "dz", "sah", "ra", "med", "ia", "lab", "zen", "atlas", "nour",
             "kas", "bah", "data", "link", "sol", "agri", "mob", "pay", "edu", "san", "log",
             "ver", "tis", "oum", "rif", "tel", "cod", "fen", "yas", "mar", "kom", "pix", "bio"]
SUFFIXES = ["", " Tech", " Labs", " Solutions", " Digital", " Systems", " DZ", " Group"]
LEGAL_TOKENS = ["SARL", "EURL", "SPA", "SPAS"]

TOPIC_WORDS = {
    "platform_fr": ["plateforme", "en ligne", "service", "clients", "application mobile",
                    "mise en relation", "réservation", "paiement", "livraison", "commerce"],
    "ai_fr": ["intelligence artificielle", "données", "analyse", "algorithmes", "automatisation",
              "apprentissage", "modèle", "prédiction", "vision", "traitement"],
    "industry_fr": ["production", "agriculture", "énergie", "recyclage", "capteurs", "irrigation",
                    "fabrication locale", "matériaux", "qualité", "exploitation"],
    "health_edu_fr": ["santé", "patients", "médecins", "formation", "étudiants", "cours",
                      "suivi", "diagnostic", "apprentissage", "établissements"],
    "en": ["platform", "users", "solution", "management", "based", "smart", "digital",
           "services", "helps", "businesses"],
    "ar": ["منصة", "خدمات", "رقمية", "حلول", "تطبيق", "الزبائن", "تسيير", "ذكية", "مؤسسات",
           "توصيل"],
}
# Function words between content words, so that texts read as sentences of their language.
CONNECTORS: dict[str, list[str]] = {
    "fr": ["de", "pour les", "et", "avec une", "dans le", "sur la", "des", "qui", "est une"],
    "en": ["for the", "and", "with a", "of", "to", "in the", "that", "is a"],
    "ar": [],
}
PROFILE_TOPICS = [
    ["platform_fr", "platform_fr", "en"],
    ["platform_fr", "health_edu_fr", "ar"],
    ["industry_fr", "industry_fr", "platform_fr"],
    ["ai_fr", "platform_fr", "en"],
    ["ai_fr", "ai_fr", "en"],
]
QUALIFICATIONS = ["Ingénieur d'état", "Master", "Doctorat", "Licence", "Technicien supérieur",
                  "MBA", "Autodidacte"]
FILLER_HEADERS = [
    "Site web / الموقع", "Date de dépôt / تاريخ الإيداع", "Statut du dossier / حالة الملف",
    "Commentaire du comité / ملاحظات اللجنة", "Incubateur / الحاضنة",
    "Chiffre d'affaires déclaré / رقم الأعمال", "Marché ciblé / السوق المستهدف",
    "Type d'innovation / نوع الابتكار", "Propriété intellectuelle / الملكية الفكرية",
    "Nombre de fondateurs / عدد المؤسسين", "Réseaux sociaux / وسائل التواصل",
    "Date de labellisation / تاريخ التسمية", "Session du comité / دورة اللجنة",
    "Référence interne / المرجع", "Mode de financement / طريقة التمويل",
    "Besoin exprimé / الاحتياج", "Capital social / رأس المال", "Registre de commerce / السجل",
    "NIF / رقم التعريف الجبائي", "Observations / ملاحظات", "Pièces jointes / المرفقات",
    "Langue du dossier / لغة الملف", "Source d'information / مصدر المعلومة",
    "Accompagnement / المرافقة", "Prix et distinctions / الجوائز", "Export / التصدير",
    "Partenaires / الشركاء", "Stade de levée / مرحلة التمويل", "Âge du porteur / سن صاحب المشروع",
    "Niveau d'étude / المستوى الدراسي", "Université / الجامعة",
]
PII_HEADERS = ["Nom/ اللقب", "Prénom / الاسم", "E-mail / البريد الالكتروني",
               "Téléphone / الهاتف", "NIN / رقم التعريف الوطني", "Adresse / العنوان"]


@dataclass
class SyntheticStudy:
    out_dir: Path
    truth: pd.DataFrame
    files: dict[str, Path]


def _choice(rng: np.random.Generator, items: list[Any], p: list[float] | None = None) -> Any:
    return items[int(rng.choice(len(items), p=p))]


def _name(rng: np.random.Generator, used: set[str]) -> str:
    while True:
        parts = [str(_choice(rng, SYLLABLES)) for _ in range(int(rng.integers(2, 4)))]
        name = "".join(parts).capitalize() + str(_choice(rng, SUFFIXES))
        key = name.upper().replace(" ", "")
        if key not in used:
            used.add(key)
            return name


def _vary_name(rng: np.random.Generator, name: str) -> str:
    """Another spelling that the name normalisation still brings back to the same key."""
    kind = int(rng.integers(0, 5))
    if kind == 0:
        return name.upper()
    if kind == 1:
        return f"{_choice(rng, LEGAL_TOKENS)} {name}"
    if kind == 2:
        return name.replace(" ", "-")
    if kind == 3:
        return f"  {name.lower()} "
    return name


def _description(rng: np.random.Generator, profile: int, cohort: int) -> str:
    topics = list(PROFILE_TOPICS[profile])
    # Planted trend: the AI topic gains ground with each cohort.
    if rng.random() < 0.04 + 0.05 * (cohort - 2021):
        topics = ["ai_fr"]
    topic = str(_choice(rng, topics))
    language = topic if topic in ("en", "ar") else "fr"
    words = []
    for _ in range(int(rng.integers(8, 18))):
        words.append(str(_choice(rng, TOPIC_WORDS[topic])))
        if CONNECTORS[language] and rng.random() < 0.6:
            words.append(str(_choice(rng, CONNECTORS[language])))
    text = " ".join(words).capitalize() + "."
    roll = rng.random()
    if roll < 0.03:
        text += " https://www.exemple-synthetique.dz/projet"
    elif roll < 0.05:
        text += " Contact : contact@exemple-synthetique.dz ou 0550 12 34 56"
    return text


def generate(
    out_dir: Path, *, n_units: int = 1138, seed: int = 42, ghost_columns: int = 120
) -> SyntheticStudy:
    """Write the four synthetic workbooks into `out_dir` and return the planted truth."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    scale = n_units / 1138
    used: set[str] = set()

    def count(reference: int, floor: int = 1) -> int:
        return max(floor, round(reference * scale))

    # ------------------------------------------------------------ latent units
    cohort = rng.choice(COHORTS, size=n_units, p=COHORT_WEIGHTS / COHORT_WEIGHTS.sum())
    profile = np.empty(n_units, dtype=int)
    for i, year in enumerate(cohort):
        weights = np.array([0.28, 0.23, 0.17, 0.20, 0.12])
        if year >= 2025:
            weights = np.array([0.20, 0.20, 0.15, 0.10, 0.35])
        if year == 2021:
            weights = np.array([0.30, 0.20, 0.17, 0.30, 0.03])
        profile[i] = rng.choice(5, p=weights)
    names = [_name(rng, used) for _ in range(n_units)]
    labels = rng.permutation(np.arange(1000, 1000 + 3 * n_units))[:n_units].astype(int)
    for i in rng.choice(n_units, size=count(9), replace=False):
        labels[i] = labels[(i + 7) % n_units]  # duplicated label numbers

    rows: list[dict[str, Any]] = []
    truth_rows: list[dict[str, Any]] = []
    shifted = set(rng.choice(n_units, size=count(14, 2), replace=False).tolist())
    shifted_stage = set(list(shifted)[: len(shifted) // 2])
    for i in range(n_units):
        p, year = int(profile[i]), int(cohort[i])
        if p == 0:
            wilaya = WILAYAS[0]
        elif p == 2:
            wilaya = WILAYAS[int(rng.integers(1, len(WILAYAS)))]
        else:
            wilaya = WILAYAS[0] if rng.random() < 0.5 else WILAYAS[int(rng.integers(1, len(WILAYAS)))]
        roll = rng.random()
        if roll < 0.28:
            wilaya_cell: Any = f"{wilaya[1]}\t{wilaya[0]}"
        elif roll < 0.31 and wilaya[0] == "Alger":
            wilaya_cell = "Algiers"
        elif roll < 0.40:
            wilaya_cell = wilaya[0].upper() + " "
        else:
            wilaya_cell = wilaya[0]

        gender = str(_choice(rng, ["homme", "femme", "mixte"], [0.85, 0.12, 0.03]))
        gender_cell: Any = _choice(rng, GENDER_SPELLINGS[gender])
        if rng.random() < 0.02:
            gender_cell = None

        favoured = PROFILE_SECTORS[p]
        sector = SECTORS[int(_choice(rng, favoured))] if rng.random() < 0.7 else _choice(rng, SECTORS)
        sector_cell: Any = sector + " " if rng.random() < 0.05 else sector
        if rng.random() < 0.01:
            sector_cell = None

        stage = str(_choice(rng, STAGES, PROFILE_STAGE[p]))
        stage_cell: Any = STAGE_VARIANTS.get(stage, stage) if rng.random() < 0.1 else stage
        form_cell: Any = _choice(rng, FORMS, PROFILE_FORM[p])
        if i in shifted:  # a shifted row: a value of another column sits in a closed-list column
            if i in shifted_stage:
                stage_cell = _choice(rng, ["www.exemple-synthetique.dz", names[i], "Master"])
            else:
                form_cell = _choice(rng, ["Produit prêt", "Alger", "3"])
        if rng.random() < 0.03:
            stage_cell = None

        staff: Any = int(np.clip(rng.lognormal([1.3, 0.6, 1.2, 2.2, 1.0][p], 0.7), 1, 400))
        roll = rng.random()
        if roll < 0.011:
            staff = _choice(rng, ["5 à 10", "N/A", "trois", "10+"])
        elif roll < 0.02:
            staff = None

        age = int(_choice(rng, [0, 1, 2, 3, 4, 5, 6, 7, 8],
                          [0.38, 0.22, 0.14, 0.09, 0.06, 0.04, 0.03, 0.02, 0.02]))
        if p == 3:
            age = min(8, age + 2)
        created: Any = datetime(year - age, int(rng.integers(1, 13)), int(rng.integers(1, 28)))
        roll = rng.random()
        if roll < 0.004:
            created = datetime(year - int(rng.integers(10, 20)), 5, 2)  # beyond the bound
        elif roll < 0.006:
            created = datetime(year + 1, 3, 9)  # creation after the label
        elif roll < 0.016:
            created = _choice(rng, ["vers 2019", "en cours", "?"])
        elif roll < 0.03:
            created = None

        description: Any = _description(rng, p, year)
        if rng.random() < 0.002:
            description = None

        row: dict[str, Any] = {
            H_YEAR: year, H_LABEL: int(labels[i]), H_NAME: names[i], H_DESC: description,
            H_SECTOR: sector_cell, H_STAGE: stage_cell, H_STAFF: staff, H_CREATED: created,
            H_GENDER: gender_cell, H_WILAYA: wilaya_cell, H_FORM: form_cell,
            H_QUALIF: _choice(rng, QUALIFICATIONS),
            PII_HEADERS[0]: f"Nom{i:04d}", PII_HEADERS[1]: f"Prenom{i:04d}",
            PII_HEADERS[2]: f"personne{i:04d}@exemple-synthetique.dz",
            PII_HEADERS[3]: f"0550{i:06d}", PII_HEADERS[4]: f"{10**17 + i}",
            PII_HEADERS[5]: f"{i} rue Synthétique",
        }
        for j, header in enumerate(FILLER_HEADERS):
            row[header] = f"v{j}-{int(rng.integers(0, 9))}" if rng.random() < 0.6 else None
        rows.append(row)
        truth_rows.append({"unit": i, "name": names[i], "profile": p, "cohort": year,
                           "shifted_row": i in shifted})

    truth = pd.DataFrame(truth_rows)
    truth["accumulator"] = False
    truth["extreme_growth"] = False
    headers = list(rows[0].keys())

    # ------------------------------------------------------------------- B1
    book = Workbook(write_only=True)
    sheet = book.create_sheet("liste des startups")
    sheet.append(headers)  # ghost columns have no header
    ghost_at = {int(r): int(c) for r, c in zip(
        rng.choice(n_units, size=min(n_units, ghost_columns), replace=False),
        rng.permutation(ghost_columns)[: min(n_units, ghost_columns)], strict=True)}
    for i, row in enumerate(rows):
        cells = [row[h] for h in headers]
        if i in ghost_at:
            cells += [None] * ghost_at[i] + ["x"]
        sheet.append(cells)
    if ghost_columns:
        # Rows that hold nothing but a stray cell in a ghost column: empty once purged.
        sheet.append([None] * (len(headers) + ghost_columns - 1) + ["fin"])
        sheet.append([None] * len(headers) + ["x"])

    # Renewals: mostly first-cohort units, a few names unknown to the main sheet.
    first = [i for i in range(n_units) if cohort[i] == 2021]
    renewed = rng.choice(first, size=min(len(first), count(63)), replace=False).tolist()
    sheet = book.create_sheet("liste startup renouvellement")
    sheet.append([H_NAME, "Date de renouvellement"])
    for i in renewed:
        sheet.append([_vary_name(rng, names[i]), datetime(2025, int(rng.integers(1, 7)), 15)])
    for _ in range(count(16)):
        sheet.append([_name(rng, used), datetime(2025, 3, 1)])

    sheet = book.create_sheet("Liste Scale up")
    sheet.append(["Dénomination", "Année"])
    for _ in range(7):
        sheet.append([_name(rng, used), 2024])

    # Exemption requests: several per firm, an overloaded AVIS column, names typed freely.
    accumulators = rng.choice(
        [i for i in range(n_units) if profile[i] == 3], size=count(13, 3), replace=False
    ).tolist()
    truth.loc[accumulators, "accumulator"] = True
    exo_firms = [names[i] for i in accumulators] + [_name(rng, used) for _ in range(count(10))]
    sheet = book.create_sheet("Exoneration")
    sheet.append(["N°", "Raison sociale", "AVIS"])
    for k in range(count(116)):
        firm = exo_firms[k % len(exo_firms)]
        avis: Any = _choice(rng, ["OK", " ok", datetime(2024, 6, 3), None, "en attente"])
        sheet.append([k + 1, _vary_name(rng, firm), avis])
    path_b1 = out_dir / FILE_B1
    book.save(path_b1)

    # ------------------------------------------------------------------- B2
    book = Workbook(write_only=True)
    sheet = book.create_sheet("DBD Globale ")
    sheet.append(["Numero de label", "Année", "Type demandeur", H_WILAYA, "Genre", H_DESC,
                  "CV des fondateurs / السيرة الذاتية", "Business plan / مخطط الأعمال",
                  "Statut"])
    in_b2 = rng.choice(n_units, size=count(525), replace=False).tolist()
    written: set[int] = set()
    for i in in_b2:
        # A label number appears once in this source, as in the real one: the original
        # script would otherwise multiply population rows (docs/SPEC.md, quirk P13).
        if int(labels[i]) in written:
            continue
        written.add(int(labels[i]))
        year_cell: Any = int(cohort[i]) if rng.random() < 0.98 else None
        sheet.append([int(labels[i]), year_cell, "Startup", rows[i][H_WILAYA], rows[i][H_GENDER],
                      rows[i][H_DESC], "cv.pdf" if rng.random() < 0.6 else None,
                      "bp.pdf" if rng.random() < 0.5 else None, "Labellisé"])
    for k in range(count(617)):
        kind = _choice(rng, ["Startup", "Projet innovant", "Incubateur"], [0.3, 0.55, 0.15])
        label_cell: Any = None if kind == "Startup" else int(900_000 + k)
        sheet.append([label_cell, int(_choice(rng, COHORTS)), kind, "Alger", "Homme", None,
                      "cv.pdf" if rng.random() < 0.5 else None, None, "En cours"])
    path_b2 = out_dir / FILE_B2
    book.save(path_b2)

    # ------------------------------------------------------------------- B3
    # Fund beneficiaries: the accumulators first, then established firms, then others.
    pool = accumulators + [i for i in rng.permutation(n_units) if profile[i] == 3
                           and i not in accumulators]
    pool += [int(i) for i in rng.permutation(n_units) if i not in set(pool)]
    funded = pool[: count(86, 5)]
    book = Workbook(write_only=True)
    sheet = book.create_sheet("Situation")
    sheet.append(["N°", "Raison sociale", "Montant Engagement", "Taux Capital ASF",
                  "Total décaissement CCA", "Etat financement"])
    participations: list[str] = [_vary_name(rng, names[i]) for i in funded]
    participations += [_name(rng, used) for _ in range(count(12))]
    # Near misses that normalisation cannot recover: they belong to the manual review queue.
    participations += [names[i][:-1] + "x" for i in pool[len(funded): len(funded) + count(5)]]
    participations += participations[: count(5)]  # several participations for the same firm
    undisbursed = set(rng.choice(len(participations), size=count(19), replace=False).tolist())
    for k, firm in enumerate(participations):
        committed = float(round(rng.lognormal(16.5, 0.8), -3))
        paid = 0.0 if k in undisbursed else float(round(committed * rng.uniform(0.2, 1.0), -3))
        sheet.append([k + 1, firm, committed, round(float(rng.uniform(0.05, 0.45)), 3), paid,
                      _choice(rng, ["Décaissé", "En cours", "Signé"])])
    path_b3 = out_dir / FILE_B3
    book.save(path_b3)

    # ------------------------------------------------------------------- B4
    documented = rng.choice(n_units, size=count(226, 8), replace=False).tolist()
    extreme = documented[: count(4, 2)]
    truth.loc[extreme, "extreme_growth"] = True
    book = Workbook(write_only=True)
    sheet = book.create_sheet("Feuil1")
    sheet.append(["Situation fiscale des start-ups (données synthétiques)"])
    sheet.append([None, "Identification", None, None, None, None, "Exercice", "Compte de résultat",
                  None, None, None, None, None, "Chiffre d'affaires", None])
    sheet.append(["N°", "Raison sociale", "Effectif", "Wilaya", "Activité", "Régime", "Année",
                  "Production", "Consommation", "Valeur ajoutée", "EBE", "Résultat", "Impôt",
                  "CA n", "CA n-1"])
    line = 0

    def financial_row(firm: str, year: Any, growth: float | None) -> list[Any]:
        nonlocal line
        line += 1
        roll = rng.random()
        if growth is not None:
            before = float(round(rng.lognormal(14, 1.0)))
            turnover: Any = float(round(before * (1 + growth)))
            previous: Any = before
        elif roll < 0.14:
            before = float(round(rng.lognormal(14, 1.0)))
            turnover, previous = float(round(before * rng.uniform(0.6, 1.8))), before
        elif roll < 0.21:
            turnover, previous = float(round(rng.lognormal(14, 1.0))), 0
        else:
            turnover, previous = 0, 0  # ambiguous zeros: no activity or no declaration
        production = float(round(rng.lognormal(14, 1.0))) if turnover else 0
        consumption = float(round(production * rng.uniform(0.3, 0.9)))
        staff: Any = int(rng.integers(1, 40)) if rng.random() < 0.8 else None
        return [line, firm, staff, "Alger", "Services", "Réel", year, production, consumption,
                production - consumption, None, None, None, turnover, previous]

    for i in documented:
        growth = float(rng.uniform(8, 30)) if i in extreme else None
        fiscal: Any = int(_choice(rng, [2022, 2023, 2024])) if rng.random() < 0.45 else None
        sheet.append(financial_row(_vary_name(rng, names[i]), fiscal, growth))
    for i in rng.choice(documented, size=count(56), replace=False).tolist():
        # A second fiscal year for the same firm.
        fiscal = int(_choice(rng, [2021, 2022, 2023])) if rng.random() < 0.5 else None
        sheet.append(financial_row(_vary_name(rng, names[i]), fiscal, None))
    for _ in range(count(4)):
        missing_turnover = financial_row(_name(rng, used), None, None)
        missing_turnover[13] = None
        sheet.append(missing_turnover)
    path_b4 = out_dir / FILE_B4
    book.save(path_b4)

    return SyntheticStudy(
        out_dir=out_dir,
        truth=truth,
        files={"b1": path_b1, "b2": path_b2, "b3": path_b3, "b4": path_b4},
    )
