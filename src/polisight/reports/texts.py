"""The parts of a report that rest on texts: what the documents say, what the contributions raise.

A document is quoted, with its place. A contribution never is.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from polisight.disclosure.export import ExportBundle
from polisight.library.passages import pages_of
from polisight.reports import charts
from polisight.reports.effects import diagnostics_table
from polisight.reports.effects import t as effect_text
from polisight.reports.model import Bullets, Figure, Heading, Paragraph, Report, Table

LIVE, BROKEN = {"candidate", "validated"}, {"not_credible"}
T: dict[str, tuple[str, str]] = {
    "h_documents": ("What the documents say", "Ce que disent les documents"),
    "documents_note": (
        "Each statement was read in the documents of the evidence library by a local language model, and is "
        "kept with the words that support it. Those words were found again in the text; whether they support "
        "the statement is for the reviewer to judge.",
        "Chaque énoncé a été lu dans les documents de la bibliothèque par un modèle de langue local, et il "
        "est donné avec les mots qui l'appuient. Ces mots ont été retrouvés dans le texte ; c'est au "
        "relecteur de juger s'ils appuient l'énoncé."),
    "asked": ("Question asked: {q}", "Question posée : {q}"),
    "own_words": ("(in the words of the document)", "(dans les termes du document)"),
    "c_quotes": ("{id}: words of the documents", "{id} : termes des documents"),
    "words": ("Words", "Termes"), "place": ("Place", "Emplacement"),
    "h_voices": ("What the contributions raise", "Ce qu'évoquent les contributions"),
    "voices_note": ("Contributions were coded by a local language model with a codebook that a person "
                    "approved. No contribution is quoted. A share is a share of the contributions, not of "
                    "the population; one contribution can raise several themes.",
                    "Les contributions ont été codées par un modèle de langue local, avec une grille "
                    "approuvée par une personne. Aucune contribution n'est citée. Une part se rapporte aux "
                    "contributions, et non à la population ; une contribution peut évoquer plusieurs "
                    "thèmes."),
    "c_themes": ("Themes, in % of the contributions coded", "Thèmes, en % des contributions codées"),
    "c_groups": ("Contributions that raise each theme, in %, and agreement of the coding",
                 "Contributions qui évoquent chaque thème, en %, et accord du codage"),
    "c_codebook": ("Codebook: what each theme covers", "Grille : ce que recouvre chaque thème"),
    "c_pairs": ("Themes raised together, in number of contributions",
                "Thèmes évoqués ensemble, en nombre de contributions"),
    "theme": ("Theme", "Thème"), "definition": ("Definition", "Définition"), "all": ("All", "Ensemble"),
    "kappa": ("Kappa", "Kappa"), "verdict": ("Reading", "Lecture"), "together": ("Together", "Ensemble"),
    "and": ("and", "et"), "not_assessed": ("not assessed", "non évalué"),
    "withheld": ("withheld", "non divulgué"),
    "h_checks": ("Checks of the coding", "Contrôles du codage"),
    "approved": ("Codebook approved by {by}; {n} contributions coded by a person ({who}) without seeing the "
                 "model's codes; model {model}.",
                 "Grille approuvée par {by} ; {n} contributions codées par une personne ({who}) sans voir "
                 "les codes du modèle ; modèle {model}."),
    "nobody": ("Codebook approved by {by}; no sample was coded by a person; model {model}.",
               "Grille approuvée par {by} ; aucun échantillon codé par une personne ; modèle {model}."),
}


def t(key: str, lang: str, **values: object) -> str:
    found = T[key][0 if lang == "en" else 1]
    return found.format(**values) if values else found


def _pick(text: dict[str, str], lang: str) -> str:
    return text.get(lang) or text.get("en", "")


def documents(report: Report, found: list[dict[str, Any]], lang: str, level: int = 2) -> None:
    report.add(Heading(t("h_documents", lang), level), Paragraph(t("documents_note", lang), "note"))
    asked = ""
    for f in found:
        block = f["document"]
        if block["question"] != asked:
            asked = block["question"]
            report.add(Paragraph(t("asked", lang, q=asked), "lead"))
        report.add(Heading(f"{f['id']} ({effect_text(f['status'], lang)})", level + 1),
                   Paragraph(block["claim"] or t("own_words", lang)))
        rows = []
        for s in block["sources"]:
            page = pages_of(s["page"], s["last_page"])  # "page" is the same word in both languages
            rows.append([f"“{s['quote']}”" if lang == "en" else f"« {s['quote']} »",
                         ", ".join(p for p in (s["title"], s["section"], page) if p)])
        report.add(Table([t("words", lang), t("place", lang)], rows, t("c_quotes", lang, id=f["id"])))


def voices(report: Report, bundle: ExportBundle, found: list[dict[str, Any]], lang: str,
           level: int = 2) -> None:
    found = sorted(found, key=lambda f: f["status"] in BROKEN)
    report.add(Heading(t("h_voices", lang), level), Paragraph(t("voices_note", lang), "note"))
    block = found[0]["qualitative"]
    who = {"by": block["codebook"]["approved_by"], "model": block["coding"]["model"]}
    agreement = block["agreement"]
    report.add(Paragraph(t("approved", lang, n=agreement["contributions"], who=agreement["coded_by"], **who)
                         if agreement["coded_by"] else t("nobody", lang, **who)))
    names = {f["qualitative"]["code"]: _pick(f["qualitative"]["label"], lang) for f in found}
    whole = {f["id"]: next(s for s in f["statistics"] if not s["group"]) for f in found}
    # Themes whose coding is not credible are in the table and in the list, not in the drawing.
    drawn = sorted(((names[f["qualitative"]["code"]], float(whole[f["id"]]["value"])) for f in found
                    if f["status"] in LIVE and whole[f["id"]]["value"] is not None), key=lambda b: -b[1])
    if drawn:
        caption = t("c_themes", lang)
        report.add(Figure(charts.horizontal_bars(drawn, label=caption, maximum=max(v for _, v in drawn),
                                                 digits=1), caption, caption))
    groups = list(dict.fromkeys(s["group"] for f in found for s in f["statistics"] if s["group"]))
    rows = []
    for f in found:
        by = {s["group"]: s for s in f["statistics"] if s["unit"] == "%"}
        shares = [t("withheld", lang) if g not in by or by[g]["value"] is None else f"{by[g]['value']:.1f}"
                  for g in ("", *groups)]
        value = f["qualitative"]["agreement"]["kappa"]
        rows.append([f["id"], names[f["qualitative"]["code"]], *shares,
                     t("not_assessed", lang) if value is None else f"{value:.2f}",
                     effect_text(f["status"], lang)])
    heads = ["Id", t("theme", lang), t("all", lang), *groups, t("kappa", lang), t("verdict", lang)]
    report.add(Table(heads, rows, t("c_groups", lang),
                     numeric_columns=list(range(2, 4 + len(groups)))))
    report.add(Bullets([f"{f['id']}: {f['statement']['text'][lang]}" for f in found]))
    pairs = bundle.get("qualitative_cooccurrence")
    if pairs is not None:
        live = {f["qualitative"]["code"] for f in found if f["status"] in LIVE}
        listed = [[f"{names[p['first']]} {t('and', lang)} {names[p['second']]}", str(int(p["cell_n"]))]
                  for p in pairs.to_dict("records") if {p["first"], p["second"]} <= live
                  and not pd.isna(p["cell_n"])]
        if listed:
            report.add(Table([t("theme", lang), t("together", lang)], listed, t("c_pairs", lang),
                             count_columns=[1], numeric_columns=[1]))
    report.add(Table([t("theme", lang), t("definition", lang)],
                     [[names[f["qualitative"]["code"]], f["qualitative"]["definition"]] for f in found],
                     t("c_codebook", lang)))
    report.add(Heading(t("h_checks", lang), level + 1))
    for f in found:
        report.add(diagnostics_table(f"{f['id']}, {names[f['qualitative']['code']]}",
                                     f["qualitative"]["diagnostics"], lang))


def add_texts(report: Report, bundle: ExportBundle, lang: str) -> None:
    """A run without documents or contributions leaves the report unchanged."""
    shown = [f for f in bundle.findings if f["status"] in LIVE | BROKEN]
    quoted = [f for f in shown if f["kind"] == "document_evidence"]
    themes = [f for f in shown if f["kind"] == "qualitative_theme"]
    if quoted:
        documents(report, quoted, lang)
    if themes:
        voices(report, bundle, themes, lang)
