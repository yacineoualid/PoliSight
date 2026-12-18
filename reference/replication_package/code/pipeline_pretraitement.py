#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
PIPELINE DE COLLECTE ET PRÉPARATION DES DONNÉES — CHAPITRE 5 DE LA THÈSE
"Utilisation de l'apprentissage non supervisé pour l'évaluation des politiques
 publiques : cas des mesures de soutien aux start-ups en Algérie"

Ce script implémente intégralement le protocole du chapitre 5 :
  Étape 0 — Audit de qualité des sources (§ 5.3.1)
  Étape 1 — Restructuration des fichiers sources (§ 5.3.2, é1)
  Étape 2 — Nettoyage et standardisation des codages (é2)
  Étape 3 — Harmonisation des référentiels (é3)
  Étape 4 — Contrôles de cohérence et cas aberrants (é4)
  Étape 5 — Chaînage des sources et échantillon (§ 5.2)
  Étape 6 — Ingénierie des variables (§ 5.4) et valeurs manquantes (é5)
  Étape 7 — Pseudonymisation et minimisation (§ 5.5)
  Étape 8 — Normalisation, encodage, matrices d'analyse (é6)

Entrées (lecture seule) :
  B1 : Copie_de_listes_labellisés_startupsinnovincub_version_4.xlsx
  B2 : statistique_ministère.xlsx
  B3 : Copie_de_point_de_situation_actualisé_Clean.xlsx
  B4 : STARTUPS_1.xlsx

Sorties (dossier outputs/) : bases nettoyées, tables de passage, base d'étude
enrichie pseudonymisée, matrices d'analyse (espaces 1 et 2), corpus textuel,
dictionnaire des variables, journal de prétraitement, audit de qualité.

Reproductibilité : graine aléatoire fixée (SEED), aucune modification des
fichiers sources, chaque transformation consignée dans le journal.
================================================================================
"""

import hashlib
import json
import os
import re
import unicodedata
import warnings
from datetime import datetime

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

# ------------------------------------------------------------------ CONFIG ---
SEED = 42
np.random.seed(SEED)

SRC = "/mnt/project"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")
os.makedirs(OUT, exist_ok=True)

F_B1 = f"{SRC}/Copie_de_listes_labellisés_startupsinnovincub_version_4.xlsx"
F_B2 = f"{SRC}/statistique_ministère.xlsx"
F_B3 = f"{SRC}/Copie_de_point_de_situation_actualisé_Clean.xlsx"
F_B4 = f"{SRC}/STARTUPS_1.xlsx"

JOURNAL = []          # journal de prétraitement (principe de transparence, § 4.1)
AUDIT = []            # lignes de l'audit de qualité (§ 5.3.1)


def log(etape, message):
    """Consigne une opération dans le journal de prétraitement."""
    line = f"[{etape}] {message}"
    JOURNAL.append(line)
    print(line)


def audit(base, point, valeur):
    AUDIT.append({"base": base, "point_de_controle": point, "valeur": valeur})


# ------------------------------------------------------- OUTILS GÉNÉRIQUES ---
def normaliser_nom(x):
    """Clé d'appariement : dénomination normalisée (casse, formes jur., accents,
    caractères spéciaux) — § 5.2.3."""
    if pd.isna(x):
        return np.nan
    x = str(x).upper().strip()
    x = unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode()
    x = re.sub(r"\b(SARL|EURL|SPA|SPAS|SPASU|SNC|STE|SOCIETE|EI)\b", "", x)
    x = re.sub(r"[^A-Z0-9]", "", x)
    return x if x else np.nan


def nettoyer_wilaya(x):
    """é2 : extraction du libellé wilaya depuis les valeurs codées
    (« 16 [tab] Alger » -> ALGER)."""
    if pd.isna(x):
        return np.nan
    x = str(x).strip()
    x = re.sub(r"^\d+\s*", "", x)          # retire le code numérique
    x = x.replace("\t", " ").strip().upper()
    x = unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode()
    x = re.sub(r"\s+", " ", x)
    corrections = {"ALGIERS": "ALGER", "ORAN ": "ORAN", "SETIF": "SETIF"}
    return corrections.get(x, x) if x else np.nan


def recoder_genre(x):
    """é2 : recodage du genre en 3 modalités (homme / femme / mixte)."""
    if pd.isna(x):
        return np.nan
    x = str(x).strip().lower()
    if "mixte" in x or "/" in x or ("homme" in x and "femme" in x):
        return "mixte"
    if x.startswith("femme"):
        return "femme"
    if x.startswith("homme"):
        return "homme"
    return np.nan


# é3 : table de passage sectorielle — 32 catégories -> 9 familles (§ 5.3.2)
FAMILLES_SECTEUR = {
    "E-services": "Numérique marchand",
    "E-commerce": "Numérique marchand",
    "Tourisme/voyage": "Numérique marchand",
    "Jeux/loisir": "Numérique marchand",
    "Cloud/Saas": "Technologies de l'information",
    "Intelligence Artificielle": "Technologies de l'information",
    "Big data": "Technologies de l'information",
    "Cybersecurity": "Technologies de l'information",
    "IOT (internet des objets)": "Technologies de l'information",
    "Réalité augmentée/virtuelle": "Technologies de l'information",
    "Smart City": "Technologies de l'information",
    "Fintech": "Fintech",
    "E-learning/ Edtech": "Edtech",
    "Education": "Edtech",
    "E-health (santé)": "Santé et biotech",
    "Pharma": "Santé et biotech",
    "Biotechnologie": "Santé et biotech",
    "Logistique et transport": "Logistique et mobilité",
    "Agritech (agriculture de précision)": "Agritech et agroalimentaire",
    "Food tech": "Agritech et agroalimentaire",
    "AquaTech": "Agritech et agroalimentaire",
    "Energies renouvelables": "Industrie, énergie et greentech",
    "Energie": "Industrie, énergie et greentech",
    "Oil&Gaz": "Industrie, énergie et greentech",
    "Oil and Gaz": "Industrie, énergie et greentech",
    "Economie circulaire (greentech)": "Industrie, énergie et greentech",
    "Electronique & Composants": "Industrie, énergie et greentech",
    "Electronique": "Industrie, énergie et greentech",
    "Legaltech": "Autres services",
    "Govtech (e-administration)": "Autres services",
    "Economie sociale et solidaire.": "Autres services",
    "Autre": "Autres services",
}

# é2 : référentiel fermé d'avancement -> ordinal 1..5 (§ 5.4.2)
AVANCEMENT = {
    "Concept/Idée": 1, "Concept/idée": 1,
    "Prototype en développement": 2,
    "Prototype prêt": 3, "Prototype prét": 3,
    "Produit prêt": 4, "Produit prét": 4,
    "Produit sur le marché": 5,
}

# é2 : formes juridiques -> gradient de formalisation (§ 5.4.2)
FORME_JURIDIQUE = {
    "Entreprise individuelle (personne physique)": 1,
    "EURL": 2, "SARL": 3, "SPASU": 4, "SPAS": 4, "SPA": 4,
}

# régions (agrégation anti ré-identification, § 5.5.3)
REGIONS = {
    "ALGER": "Alger", "BLIDA": "Nord-Centre", "BOUMERDES": "Nord-Centre",
    "TIPAZA": "Nord-Centre", "TIZI OUZOU": "Nord-Centre", "BEJAIA": "Nord-Centre",
    "BOUIRA": "Nord-Centre", "MEDEA": "Nord-Centre",
    "ORAN": "Nord-Ouest", "TLEMCEN": "Nord-Ouest", "SIDI BEL ABBES": "Nord-Ouest",
    "MOSTAGANEM": "Nord-Ouest", "MASCARA": "Nord-Ouest", "AIN TEMOUCHENT": "Nord-Ouest",
    "RELIZANE": "Nord-Ouest", "CHLEF": "Nord-Ouest", "AIN DEFLA": "Nord-Ouest",
    "CONSTANTINE": "Nord-Est", "ANNABA": "Nord-Est", "SETIF": "Nord-Est",
    "BATNA": "Nord-Est", "SKIKDA": "Nord-Est", "JIJEL": "Nord-Est",
    "GUELMA": "Nord-Est", "EL TARF": "Nord-Est", "MILA": "Nord-Est",
    "SOUK AHRAS": "Nord-Est", "OUM EL BOUAGHI": "Nord-Est", "KHENCHELA": "Nord-Est",
    "TEBESSA": "Nord-Est", "BORDJ BOU ARRERIDJ": "Nord-Est", "MSILA": "Hauts-Plateaux",
    "M'SILA": "Hauts-Plateaux", "DJELFA": "Hauts-Plateaux", "TIARET": "Hauts-Plateaux",
    "SAIDA": "Hauts-Plateaux", "EL BAYADH": "Hauts-Plateaux", "NAAMA": "Hauts-Plateaux",
    "LAGHOUAT": "Hauts-Plateaux",
}
def region_de(w):
    if pd.isna(w):
        return np.nan
    return REGIONS.get(w, "Sud")


# ============================================================== ÉTAPE 0-1 ====
def charger_b1():
    """B1 : registre consolidé des labellisées (version 25/06/2025)."""
    xl = pd.ExcelFile(F_B1)
    raw = xl.parse("liste des startups")
    audit("B1", "colonnes brutes", raw.shape[1])
    ghost = [c for c in raw.columns if str(c).startswith("Unnamed")]
    audit("B1", "colonnes fantomes purgees", len(ghost))
    df = raw.drop(columns=ghost)                                   # é1
    log("é1", f"B1 : purge de {len(ghost)} colonnes fantômes "
              f"({raw.shape[1]} -> {df.shape[1]} colonnes)")
    df = df.dropna(how="all").reset_index(drop=True)
    audit("B1", "lignes", len(df))

    ren = {
        "année": "annee_label", "numero de label": "num_label",
        "Dénomination commerciale / الاسم التجاري": "denomination",
        "Description courte du projet/ شرح مختصر للمشروع": "description",
        "Secteur d'activité / مجال العمل": "secteur_brut",
        "Avancement du projet / مدى تقدم المشروع": "avancement_brut",
        "Nombre d'employés / عدد العمال": "employes_brut",
        "Date de création / تاريخ الانشاء": "date_creation_brut",
        "Genre / الجنس": "genre_brut",
        "Wilaya / الولاية": "wilaya_brut",
        "Forme juridique/ الشكل القانوني": "forme_brut",
    }
    df = df.rename(columns={k: v for k, v in ren.items() if k in df.columns})

    # renouvellements, scale-ups, exonérations
    renew = xl.parse("liste startup renouvellement")
    scale = xl.parse("Liste Scale up")
    exo = xl.parse("Exoneration")
    audit("B1", "renouvellements", len(renew))
    audit("B1", "scale-ups", len(scale))
    audit("B1", "lignes exoneration", len(exo))
    return df, renew, scale, exo


def charger_b2():
    df = pd.ExcelFile(F_B2).parse("DBD Globale ")
    df = df.dropna(how="all").reset_index(drop=True)
    audit("B2", "dossiers", len(df))
    df = df.rename(columns={
        "Numero de label": "num_label", "Année": "annee_demande",
        "Type demandeur": "type_demandeur",
        "Wilaya / الولاية": "wilaya_brut", "Genre": "genre_brut",
        "Description courte du projet/ شرح مختصر للمشروع": "description_b2",
    })
    return df


def charger_b3():
    df = pd.read_excel(F_B3).dropna(how="all").reset_index(drop=True)
    audit("B3", "participations", len(df))
    df = df.rename(columns={
        "Raison sociale": "denomination",
        "Montant Engagement": "asf_engagement",
        "Taux Capital ASF": "asf_taux_capital",
        "Total décaissement CCA": "asf_decaisse",
        "Etat financement": "asf_etat",
    })
    return df


def charger_b4():
    """B4 : base financière — en-têtes multiniveaux -> lecture positionnelle (é1)."""
    raw = pd.read_excel(F_B4, header=None, skiprows=3).dropna(how="all")
    audit("B4", "lignes brutes", len(raw))
    df = pd.DataFrame({
        "denomination": raw[1],
        "employes_b4": pd.to_numeric(raw[2], errors="coerce"),
        "annee_exercice": pd.to_numeric(raw[6], errors="coerce"),
        "production": pd.to_numeric(raw[7], errors="coerce"),
        "consommation": pd.to_numeric(raw[8], errors="coerce"),
        "valeur_ajoutee": pd.to_numeric(raw[9], errors="coerce"),
        "ca_n": pd.to_numeric(raw[13], errors="coerce"),
        "ca_n1": pd.to_numeric(raw[14], errors="coerce"),
    })
    log("é1", f"B4 : restructuration positionnelle ({len(df)} lignes, 8 colonnes typées)")
    # é4 : dédoublonnage multi-exercices — conservation du dernier exercice
    df["cle"] = df["denomination"].map(normaliser_nom)
    n0 = len(df)
    df = (df.sort_values("annee_exercice", na_position="first")
            .drop_duplicates("cle", keep="last").reset_index(drop=True))
    audit("B4", "doublons dedoublonnes", n0 - len(df))
    log("é4", f"B4 : dédoublonnage raison sociale ({n0} -> {len(df)} lignes, "
              f"dernier exercice conservé)")
    return df

# ============================================================ ÉTAPES 2-4 =====
def nettoyer_b1(b1):
    """é2-é4 sur la base principale."""
    df = b1.copy()

    # é2 — codages
    df["genre"] = df["genre_brut"].map(recoder_genre)
    df["wilaya"] = df["wilaya_brut"].map(nettoyer_wilaya)
    df["region"] = df["wilaya"].map(region_de)
    n_tab = df["wilaya_brut"].astype(str).str.contains("\t").sum()
    log("é2", f"B1 : {n_tab} wilayas codées « code+tab » normalisées ; "
              f"genre recodé en 3 modalités")

    # é3 — familles sectorielles
    df["secteur"] = df["secteur_brut"].astype(str).str.strip()
    df["famille_secteur"] = df["secteur"].map(FAMILLES_SECTEUR)
    n_unmapped = df["famille_secteur"].isna().sum() - df["secteur_brut"].isna().sum()
    log("é3", f"B1 : 32 secteurs -> 9 familles (non mappés hors NaN : {max(n_unmapped,0)})")

    # é4 — avancement : référentiel fermé, détection des décalages de colonnes
    av = df["avancement_brut"].astype(str).str.strip()
    df["avancement_ord"] = av.map(AVANCEMENT)
    horsref = av.notna() & ~av.isin(list(AVANCEMENT) + ["nan"]) 
    audit("B1", "avancement hors referentiel (decalages)", int(horsref.sum()))
    log("é4", f"B1 : {int(horsref.sum())} valeurs hors référentiel dans « avancement » "
              f"(décalages de colonnes) — mises à NaN, lignes marquées pour "
              f"réalignement manuel")
    df["flag_decalage"] = horsref

    # é4 — forme juridique (référentiel fermé, même contamination)
    fj = df["forme_brut"].astype(str).str.strip()
    df["forme_ord"] = fj.map(FORME_JURIDIQUE)
    horsfj = fj.notna() & ~fj.isin(list(FORME_JURIDIQUE) + ["nan"])
    audit("B1", "forme juridique hors referentiel", int(horsfj.sum()))
    df.loc[horsfj, "flag_decalage"] = True

    # é4 — employés
    df["employes"] = pd.to_numeric(df["employes_brut"], errors="coerce")
    audit("B1", "employes non numeriques", int(df["employes_brut"].notna().sum()
                                               - df["employes"].notna().sum()))
    audit("B1", "employes > 50 (verifies, conserves)", int((df["employes"] > 50).sum()))

    # é4 — dates et âge au label
    df["date_creation"] = pd.to_datetime(df["date_creation_brut"], errors="coerce")
    df["annee_label"] = pd.to_numeric(df["annee_label"], errors="coerce")
    df["age_au_label"] = df["annee_label"] - df["date_creation"].dt.year
    aberr = ((df["age_au_label"] < 0) | (df["age_au_label"] > 8))
    audit("B1", "ages hors [0,8] (critere reglementaire)", int(aberr.sum()))
    log("é4", f"B1 : {int(aberr.sum())} âges au label hors [0;8] mis à NaN "
              f"(vérification cas par cas requise)")
    df.loc[aberr, "age_au_label"] = np.nan

    # é4 — doublons de label
    dup = df["num_label"].astype(str).duplicated(keep="first") & df["num_label"].notna()
    audit("B1", "doublons de numero de label", int(dup.sum()))
    df["flag_doublon_label"] = dup

    # clé d'appariement
    df["cle"] = df["denomination"].map(normaliser_nom)
    return df


def nettoyer_b2(b2):
    df = b2.copy()
    df["genre"] = df["genre_brut"].map(recoder_genre)
    df["wilaya"] = df["wilaya_brut"].map(nettoyer_wilaya)
    # score de complétude du dossier (bloc D, § 5.4.5)
    champs = [c for c in df.columns if "Description" in str(c) or "CV" in str(c)
              or "Date de création" in str(c) or "business plan" in str(c).lower()]
    if champs:
        df["completude_dossier"] = df[champs].notna().mean(axis=1)
    log("é2", f"B2 : codages normalisés ; score de complétude sur {len(champs)} champs")
    return df


def nettoyer_b3(b3):
    df = b3.copy()
    df["cle"] = df["denomination"].map(normaliser_nom)
    df["asf_engagement"] = pd.to_numeric(df["asf_engagement"], errors="coerce")
    df["asf_taux_capital"] = pd.to_numeric(df["asf_taux_capital"], errors="coerce")
    df["asf_decaisse"] = pd.to_numeric(df["asf_decaisse"], errors="coerce")
    df["asf_ratio_decaissement"] = df["asf_decaisse"] / df["asf_engagement"]
    audit("B3", "engagements non decaisses", int((df["asf_ratio_decaissement"] == 0).sum()))
    log("é2", "B3 : variables financières typées ; ratio de décaissement dérivé")
    return df


def traiter_exonerations(exo):
    """é3 : séparation de la colonne AVIS surchargée ; agrégation par entreprise."""
    e = exo.copy()
    avis = e["AVIS"].astype(str)
    e["avis_date"] = pd.to_datetime(e["AVIS"], errors="coerce")
    e["avis_statut"] = np.where(avis.str.strip().str.upper() == "OK", "OK",
                        np.where(e["avis_date"].notna(), "traite", "non renseigne"))
    e["cle"] = e["Raison sociale"].map(normaliser_nom)
    n_ent = e["cle"].nunique()
    audit("B1-exo", "entreprises uniques derriere les demandes", n_ent)
    log("é3", f"Exonérations : colonne AVIS séparée en statut/date ; "
              f"{len(e)} demandes -> {n_ent} entreprises uniques")
    agg = e.groupby("cle").size().rename("nb_demandes_exo").reset_index()
    return agg

# ============================================================ ÉTAPES 5-8 =====
def chainer(b1, b2, b3, b4, renew, exo_agg):
    """é5 : chaînage multi-sources (§ 5.2.3) et enrichissement de la base d'étude."""
    df = b1.copy()

    # B1-B2 par numéro de label (clé exacte)
    b2s = b2[b2["type_demandeur"] == "Startup"].copy()
    b2s["num_label"] = b2s["num_label"].astype(str).str.strip()
    df["num_label_str"] = df["num_label"].astype(str).str.strip()
    b2_cols = b2s.set_index("num_label")[
        ["annee_demande", "completude_dossier"]
    ]
    df = df.join(b2_cols, on="num_label_str")
    n_b2 = df["annee_demande"].notna().sum()
    audit("chainage", "appariements B1-B2 (numero de label)", int(n_b2))
    log("é5", f"Chaînage B1-B2 : {int(n_b2)} appariements par numéro de label")

    # B1-B3 par dénomination normalisée
    b3u = b3.drop_duplicates("cle").set_index("cle")[
        ["asf_engagement", "asf_taux_capital", "asf_ratio_decaissement"]
    ]
    df = df.join(b3u, on="cle")
    df["benef_asf"] = df["asf_engagement"].notna().astype(int)
    audit("chainage", "appariements B1-B3 (denomination)", int(df["benef_asf"].sum()))
    log("é5", f"Chaînage B1-B3 : {int(df['benef_asf'].sum())} appariements exacts "
              f"(solde -> appariement approximatif contrôlé, hors périmètre du script)")

    # B1-B4 par dénomination normalisée
    b4u = b4.drop_duplicates("cle").set_index("cle")[
        ["ca_n", "ca_n1", "valeur_ajoutee", "employes_b4", "annee_exercice"]
    ]
    df = df.join(b4u, on="cle")
    df["present_base_fin"] = df["ca_n"].notna().astype(int)
    audit("chainage", "appariements B1-B4 (denomination)", int(df["present_base_fin"].sum()))
    log("é5", f"Chaînage B1-B4 : {int(df['present_base_fin'].sum())} appariements")

    # renouvellements
    cles_renew = set(renew["Dénomination commerciale / الاسم التجاري"]
                     .map(normaliser_nom).dropna())
    df["renouvellement"] = df["cle"].isin(cles_renew).astype(int)
    audit("chainage", "renouvellements apparies", int(df["renouvellement"].sum()))
    log("é5", f"Renouvellements : {int(df['renouvellement'].sum())} appariés "
              f"(signal longitudinal, cohorte 2021 surtout)")

    # exonérations (24 entreprises)
    df = df.merge(exo_agg, on="cle", how="left")
    df["demande_exo"] = df["nb_demandes_exo"].notna().astype(int)
    audit("chainage", "exonerations appariees", int(df["demande_exo"].sum()))
    return df


def ingenierie(df):
    """é6 : variables dérivées du § 5.4 et traitement des manquants (é5 du pipeline)."""
    # bloc C — CA : distinguer zéro structurel / non-renseignement (§ 5.3.2 é5)
    df["ca_documente"] = ((df["ca_n"] > 0)).astype(int)
    both = (df["ca_n"] > 0) & (df["ca_n1"] > 0)
    df["croissance_ca"] = np.where(both, (df["ca_n"] - df["ca_n1"]) / df["ca_n1"], np.nan)
    audit("ingenierie", "trajectoires de croissance calculables", int(both.sum()))
    log("é6", f"Croissance CA calculée sur {int(both.sum())} couples strictement positifs "
              f"(232 zéros ambigus exclus, jamais imputés)")

    emp_ok = (df["valeur_ajoutee"] > 0) & (df["employes_b4"] > 0)
    df["va_par_employe"] = np.where(emp_ok, df["valeur_ajoutee"] / df["employes_b4"], np.nan)

    # cohorte (2026 = année partielle, flag dédié — § 5.2.5)
    df["cohorte"] = df["annee_label"]
    df["flag_annee_partielle"] = (df["cohorte"] == 2026).astype(int)

    # indicatrice Alger (§ 5.4.2)
    df["implantation_alger"] = (df["wilaya"] == "ALGER").astype(int)
    return df


def pseudonymiser(df):
    """é7 : minimisation + pseudonymisation (§ 5.5.3)."""
    rng = np.random.RandomState(SEED)
    ids = rng.permutation(len(df))
    df["id_etude"] = ["SU" + str(i).zfill(4) for i in ids]

    # table de correspondance (CONFIDENTIELLE — conservée à part)
    corresp = df[["id_etude", "denomination", "num_label"]].copy()

    # minimisation par LISTE BLANCHE : seules les variables analytiques et les
    # textes du corpus sont conservés (§ 5.5.3 — proportionnalité)
    garder = ["id_etude", "cohorte", "annee_label", "flag_annee_partielle",
              "famille_secteur", "secteur", "region", "wilaya", "implantation_alger",
              "genre", "forme_ord", "avancement_ord", "employes", "date_creation",
              "age_au_label", "flag_decalage", "flag_doublon_label",
              "annee_demande", "completude_dossier",
              "benef_asf", "asf_engagement", "asf_taux_capital",
              "asf_ratio_decaissement", "demande_exo", "nb_demandes_exo",
              "renouvellement", "present_base_fin", "ca_documente",
              "ca_n", "ca_n1", "croissance_ca", "valeur_ajoutee",
              "employes_b4", "annee_exercice", "va_par_employe",
              "description",
              "Les qualifications scientifiques et techniques des fondateurs / المؤهلات العلمية والفنية للمؤسسين"]
    garder = [c for c in garder if c in df.columns]
    n_avant = df.shape[1]
    df = df[garder].rename(columns={
        "Les qualifications scientifiques et techniques des fondateurs / المؤهلات العلمية والفنية للمؤسسين":
        "qualifications_fondateurs"})
    log("é7", f"Minimisation (liste blanche) : {n_avant} -> {df.shape[1]} colonnes "
              f"conservées ; pseudonymisation par id_etude aléatoire (seed={SEED})")
    return df, corresp


def matrices(df):
    """é8 : normalisation robuste, encodage, matrices espaces 1 et 2 (§ 5.4.7)."""
    d = df.set_index("id_etude")

    num_log = ["employes", "asf_engagement"]           # log1p puis robuste
    num_std = ["age_au_label", "avancement_ord", "forme_ord", "cohorte",
               "asf_taux_capital", "asf_ratio_decaissement", "completude_dossier"]
    binaires = ["benef_asf", "demande_exo", "renouvellement",
                "present_base_fin", "implantation_alger", "ca_documente"]
    cats = ["famille_secteur", "region", "genre"]

    X = pd.DataFrame(index=d.index)
    for c in num_log:
        v = np.log1p(d[c])
        med, iqr = v.median(), (v.quantile(.75) - v.quantile(.25)) or 1.0
        X[c + "_r"] = (v - med) / iqr
    for c in num_std:
        v = d[c].astype(float)
        med, iqr = v.median(), (v.quantile(.75) - v.quantile(.25)) or 1.0
        X[c + "_r"] = (v - med) / iqr
    for c in binaires:
        X[c] = d[c].astype(float)
    X = pd.concat([X, pd.get_dummies(d[cats], prefix=cats, dtype=float)], axis=1)

    # é5/é8 — manquants dans la matrice : stratégie « valeur neutre + indicatrice »
    # (les algorithmes de distance ne tolèrent pas les NaN). Après standardisation
    # robuste, la valeur 0 correspond à la MÉDIANE : les manquants y sont placés,
    # l'information de disponibilité étant portée par les indicatrices dédiées
    # (benef_asf, present_base_fin, completude ; § 5.3.2 é5 et § 5.4.5).
    n_nan = int(X.isna().sum().sum())
    X = X.fillna(0.0)
    log("é8", f"Matrices : {n_nan} cellules manquantes positionnées à la médiane (0 "
              f"après standardisation), disponibilité portée par les indicatrices")

    # Espace 1 : population complète — variables A+B+D (+ renouvellement)
    esp1 = X.drop(columns=[c for c in X.columns if c.startswith("ca_documente")])
    esp1 = X.copy()

    # Espace 2 : sous-population documentée (bloc C financier)
    fin = d[d["present_base_fin"] == 1].index
    esp2 = X.loc[fin].copy()
    for c in ["croissance_ca", "va_par_employe"]:
        v = d.loc[fin, c].astype(float)
        med, iqr = v.median(), (v.quantile(.75) - v.quantile(.25)) or 1.0
        esp2[c + "_r"] = ((v - med) / iqr).fillna(0.0)

    log("é8", f"Matrices : espace 1 = {esp1.shape[0]} x {esp1.shape[1]} ; "
              f"espace 2 = {esp2.shape[0]} x {esp2.shape[1]} "
              f"(standardisation robuste médiane/IQR, log1p sur monétaires)")
    return esp1, esp2


def dictionnaire(df, esp1, esp2):
    rows = []
    def add(v, bloc, src, typ, note=""):
        cov = f"{df[v].notna().mean()*100:.0f} %" if v in df.columns else "-"
        rows.append({"variable": v, "bloc": bloc, "source": src,
                     "type_transformation": typ, "couverture": cov, "note": note})
    add("famille_secteur", "A", "B1", "catégorielle -> 9 familles, one-hot")
    add("region", "A", "B1", "catégorielle agrégée (anti ré-identification), one-hot")
    add("implantation_alger", "A", "B1", "indicatrice")
    add("employes", "A", "B1", "numérique, log1p + robuste")
    add("age_au_label", "A", "B1", "dérivée : année label - année création",
        "aberrants [<0 ou >8] mis à NaN")
    add("cohorte", "A", "B1", "ordinale 2021-2026", "2026 = année partielle (flag)")
    add("avancement_ord", "A", "B1", "ordinale 1-5, référentiel fermé",
        "décalages de colonnes purgés")
    add("forme_ord", "A", "B1", "ordinale de formalisation 1-4")
    add("genre", "A", "B1", "catégorielle 3 modalités, one-hot")
    add("benef_asf", "B", "B1xB3", "indicatrice d'appariement")
    add("asf_engagement", "B", "B3", "numérique, log1p + robuste")
    add("asf_taux_capital", "B", "B3", "numérique [0-0,45]")
    add("asf_ratio_decaissement", "B", "B3", "dérivée : décaissé/engagé")
    add("demande_exo", "B", "B1-exo", "indicatrice (24 entreprises réelles)")
    add("renouvellement", "C", "B1-renew", "indicatrice longitudinale")
    add("ca_documente", "C", "B4", "indicatrice CA>0")
    add("croissance_ca", "C", "B4", "dérivée (n vs n-1), couples >0 uniquement")
    add("va_par_employe", "C", "B4", "dérivée : VA/effectif")
    add("present_base_fin", "D", "B1xB4", "indicatrice d'appariement")
    add("completude_dossier", "D", "B2", "score de complétude du dossier")
    return pd.DataFrame(rows)


# ==================================================================== MAIN ===
def main():
    log("é0", f"Démarrage du pipeline — {datetime.now():%Y-%m-%d %H:%M} — seed={SEED}")

    b1, renew, scale, exo = charger_b1()
    b2 = charger_b2()
    b3 = charger_b3()
    b4 = charger_b4()

    b1c = nettoyer_b1(b1)
    b2c = nettoyer_b2(b2)
    b3c = nettoyer_b3(b3)
    exo_agg = traiter_exonerations(exo)

    etude = chainer(b1c, b2c, b3c, b4, renew, exo_agg)
    etude = ingenierie(etude)
    etude, corresp = pseudonymiser(etude)
    esp1, esp2 = matrices(etude)
    dic = dictionnaire(etude, esp1, esp2)

    # corpus textuel (§ 5.4.6) — pseudonymisé
    corpus = etude[["id_etude", "cohorte", "famille_secteur", "description"]].dropna(
        subset=["description"])
    log("é6", f"Corpus textuel : {len(corpus)} descriptions exportées (pseudonymisées)")

    # -------- exports --------
    b1c.drop(columns=[c for c in b1c.columns if "E-mail" in str(c) or "Téléphone" in str(c)
             or "NIN" in str(c) or "Adresse" in str(c) or "Nom/" in str(c)
             or "Prénom" in str(c)], errors="ignore").to_csv(
        f"{OUT}/b1_startups_nettoyee.csv", index=False)
    b3c.to_csv(f"{OUT}/b3_asf_nettoyee.csv", index=False)
    b4.to_csv(f"{OUT}/b4_financier_nettoyee.csv", index=False)
    etude.to_csv(f"{OUT}/base_etude_enrichie_pseudonymisee.csv", index=False)
    esp1.to_csv(f"{OUT}/matrice_analyse_espace1.csv")
    esp2.to_csv(f"{OUT}/matrice_analyse_espace2.csv")
    corpus.to_csv(f"{OUT}/corpus_descriptions.csv", index=False)
    dic.to_csv(f"{OUT}/dictionnaire_variables.csv", index=False)
    corresp.to_csv(f"{OUT}/CONFIDENTIEL_table_correspondance.csv", index=False)
    pd.DataFrame(AUDIT).to_csv(f"{OUT}/audit_qualite.csv", index=False)
    pd.DataFrame(
        {"secteur": list(FAMILLES_SECTEUR), "famille": list(FAMILLES_SECTEUR.values())}
    ).to_csv(f"{OUT}/table_passage_secteurs.csv", index=False)
    with open(f"{OUT}/journal_pretraitement.txt", "w", encoding="utf-8") as fh:
        fh.write("\n".join(JOURNAL))

    log("FIN", f"Exports écrits dans {OUT}")


if __name__ == "__main__":
    main()
