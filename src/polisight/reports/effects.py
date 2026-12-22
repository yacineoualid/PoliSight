"""The part of a report that speaks of effects: impact findings, plan and deviations.

Written only for a run that holds impact findings or a locked plan, so the report of any
other run is unchanged. Statements come from the finding's template; nothing is generated.
"""

from __future__ import annotations

import re
from typing import Any

from polisight.disclosure.export import ExportBundle
from polisight.reports.model import Bullets, Heading, Paragraph, Report, Table
from polisight.validation.checklist import CHECKLIST

T: dict[str, tuple[str, str]] = {
    "h_effects": ("Effects of the policy", "Effets du dispositif"),
    "lead": ("Each effect below was estimated by a declared evaluation design. It holds only under the "
             "assumptions listed with it, which the data cannot prove.",
             "Chaque effet ci-dessous a été estimé par un plan d'évaluation déclaré. Il ne vaut que sous les "
             "hypothèses énumérées avec lui, que les données ne peuvent pas prouver."),
    "reading": ("The first part of this report describes the population and measures no effect. The section "
                "on effects is separate and names the design behind each figure.",
                "La première partie de ce rapport décrit la population et ne mesure aucun effet. La section "
                "sur les effets est distincte et nomme le plan d'évaluation derrière chaque chiffre."),
    "h_not": ("Results that are not credible", "Résultats non crédibles"),
    "not_note": ("These estimates fail a decisive diagnostic. They are shown for transparency and support no "
                 "conclusion.",
                 "Ces estimations échouent à un diagnostic décisif. Elles sont montrées par transparence et "
                 "n'appuient aucune conclusion."),
    "candidate": ("candidate, not yet reviewed", "candidat, pas encore examiné"),
    "validated": ("accepted in review", "accepté à l'examen"),
    "not_credible": ("not credible", "non crédible"), "rejected": ("not retained", "non retenu"),
    "estimand": ("What is estimated", "Ce qui est estimé"), "period": ("Entry period", "Période d'entrée"),
    "inference": ("Inference", "Inférence"), "plan": ("Analysis plan", "Plan d'analyse"),
    "prespecified": ("declared before outcomes were analysed", "déclaré avant l'analyse des résultats"),
    "deviation": ("outside the locked plan", "hors du plan verrouillé"),
    "exploratory": ("exploratory", "exploratoire"),
    "treated": ("Treated units", "Unités traitées"),
    "comparison": ("Comparison units", "Unités de comparaison"),
    "sensitivity": ("Sensitivity to an unrecorded difference",
                    "Sensibilité à une différence non enregistrée"),
    "item": ("Item", "Élément"), "value": ("Value", "Valeur"), "to": ("to", "à"),
    "c_effect": ("{id}: what the figure rests on", "{id} : ce sur quoi repose le chiffre"),
    "c_checks": ("{id}: diagnostics", "{id} : diagnostics"),
    "c_balance": ("{id}: standardised differences between the groups",
                  "{id} : écarts standardisés entre les groupes"),
    "diagnostic": ("Diagnostic", "Diagnostic"), "threshold": ("Threshold", "Seuil"),
    "verdict": ("Verdict", "Verdict"), "pass": ("satisfied", "satisfait"),
    "fail": ("not satisfied", "non satisfait"),
    "notice": ("notice", "avertissement"), "not_applicable": ("not applicable", "sans objet"),
    "max": ("at most", "au plus"), "min": ("at least", "au moins"),
    "assumptions": ("Assumptions", "Hypothèses"), "variable": ("Characteristic", "Caractéristique"),
    "before": ("Before", "Avant"), "after": ("After", "Après"),
    "h_deviations": ("Deviations from the analysis plan", "Écarts au plan d'analyse"),
    "none": ("None.", "Aucun."),
    "locked": ("Plan locked on {at} by {by}, hash {hash}.",
               "Plan verrouillé le {at} par {by}, empreinte {hash}."),
    "h_checklist": ("Reviewer's checklist for the effects", "Liste de contrôle du relecteur pour les effets"),
    "finding": ("Finding", "Constat"), "question": ("Question", "Question"), "answer": ("Answer", "Réponse"),
    "yes": ("yes", "oui"), "no": ("no", "non"),
}
INFERENCE_FR = {
    "heteroskedasticity-robust standard errors (HC2)": "erreurs types robustes à l'hétéroscédasticité (HC2)",
    "cluster-robust standard errors": "erreurs types robustes par grappes",
    "robust standard errors": "erreurs types robustes",
    "standard errors within cells": "erreurs types au sein des cellules",
}
IMPACT = ("impact_estimate", "impact_subgroup")


def t(key: str, lang: str, **values: object) -> str:
    found = T[key][0 if lang == "en" else 1]
    return found.format(**values) if values else found


def impact_findings(bundle: ExportBundle) -> list[dict[str, Any]]:
    return [f for f in bundle.findings if f["kind"] in IMPACT]


def _figure(value: float | None) -> str:
    return "–" if value is None else f"{value:.3f}".rstrip("0").rstrip(".")


def _inference(method: str, lang: str) -> str:
    if lang != "fr":
        return method
    draws = re.fullmatch(r"randomisation test, (\d+) draws", method)
    return f"test de randomisation, {draws.group(1)} tirages" if draws else INFERENCE_FR.get(method, method)


def _detail(report: Report, f: dict[str, Any], lang: str) -> None:
    impact, stats = f["impact"], {s["name"]: s for s in f["statistics"]}
    pick = lambda text: text.get(lang) or text["en"]  # noqa: E731
    period = f" {t('to', lang)} ".join(v for v in impact["estimand"]["period"].values() if v)
    rows = [[t("estimand", lang), pick(impact["estimand"]["text"])], [t("period", lang), period],
            [t("inference", lang), _inference(impact["uncertainty"]["inference"]["method"], lang)],
            [t("plan", lang), t(f["plan"]["status"], lang)],
            [t("treated", lang), _figure(stats["treated_units"]["value"])],
            [t("comparison", lang), _figure(stats["comparison_units"]["value"])]]
    if impact["sensitivity"].get("text"):
        rows.append([t("sensitivity", lang), pick(impact["sensitivity"]["text"])])
    report.add(Table([t("item", lang), t("value", lang)], rows, t("c_effect", lang, id=f["id"])))
    checks = []
    for d in impact["diagnostics"]:
        name, limit = next(iter(d["threshold"].items()))
        verdict = t(d["verdict"], lang)
        if d["verdict"] == "fail" and d["on_fail"] == "warning":
            verdict += f" ({t('notice', lang)})"
        checks.append([pick(d["label"] or {"en": d["id"]}), _figure(d["value"]),
                       f"{t(name, lang)} {_figure(limit)}", verdict])
    report.add(Table([t("diagnostic", lang), t("value", lang), t("threshold", lang), t("verdict", lang)],
                     checks, t("c_checks", lang, id=f["id"]), numeric_columns=[1]))
    if f["robustness"].get("balance"):
        report.add(Table([t("variable", lang), t("before", lang), t("after", lang)],
                         [[b["variable"], _figure(b["before"]), _figure(b["after"])]
                          for b in f["robustness"]["balance"]],
                         t("c_balance", lang, id=f["id"]), numeric_columns=[1, 2]))
    report.add(Paragraph(t("assumptions", lang) + (" :" if lang == "fr" else ":")),
               Bullets([pick(a["label"]) for a in impact["assumptions"]]))


def add_effects(report: Report, bundle: ExportBundle, lang: str) -> None:
    found = impact_findings(bundle)
    if not found and bundle.plan is None:
        return
    report.add(Heading(t("h_effects", lang)), Paragraph(t("lead", lang), "note"))
    live = [f for f in found if f["status"] in {"candidate", "validated"}]
    for f in live:
        report.add(Heading(f"{f['id']} ({t(f['status'], lang)})", 3),
                   Paragraph(f["statement"]["text"][lang]))
        _detail(report, f, lang)
    if not live:
        report.add(Paragraph(t("none", lang)))
    broken = [f for f in found if f["status"] == "not_credible"]
    if broken:
        report.add(Heading(t("h_not", lang), 3), Paragraph(t("not_note", lang), "note"))
        for f in broken:
            report.add(Paragraph(f"{f['id']}. {f['statement']['text'][lang]}"))
            _detail(report, f, lang)
    report.add(Heading(t("h_deviations", lang)))
    if bundle.plan is not None:
        lock = bundle.plan["lock"]
        report.add(Paragraph(t("locked", lang, at=lock["at"], by=lock["by"], hash=lock["hash"][:16])))
    report.add(Bullets([f"{d['id']} ({d['at'][:10]}, {d['by']}): {d['what']}. {d['why']}"
                        for d in bundle.deviations]) if bundle.deviations else Paragraph(t("none", lang)))
    rows = [[f["id"], CHECKLIST[item][lang], t(answer["answer"], lang)
             + (f". {answer['comment']}" if answer["comment"] else "")]
            for f in live for item, answer in ((f.get("review") or {}).get("checklist") or {}).items()]
    if rows:
        report.add(Heading(t("h_checklist", lang), 3),
                   Table([t("finding", lang), t("question", lang), t("answer", lang)], rows))
