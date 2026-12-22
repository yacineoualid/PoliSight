"""The part of a report that speaks of effects: impact findings, plan and deviations.

Written only for a run that holds impact findings or a locked plan, so the report of any
other run is unchanged. Statements come from the finding's template; nothing is generated.
"""

from __future__ import annotations

import re
from typing import Any

from polisight.disclosure.export import ExportBundle
from polisight.impact.common import COUNTS
from polisight.reports import charts
from polisight.reports.model import Bullets, Figure, Heading, Paragraph, Report, Table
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
    "treated_places": ("Treated places", "Lieux traités"),
    "comparison_places": ("Comparison places", "Lieux de comparaison"),
    "periods_after": ("Periods after the start", "Périodes après le début"),
    "periods_before": ("Periods before the start", "Périodes avant le début"),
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
    "note": ("About the interval", "À propos de l'intervalle"),
    "references": ("For comparison only", "Pour comparaison seulement"),
    "c_event": ("{id}: estimate by period since entry (the last period used before entry is zero)",
                "{id} : estimation par période depuis l'entrée (la dernière période utilisée avant l'entrée "
                "vaut zéro)"),
    "since": ("Periods since entry", "Périodes depuis l'entrée"), "estimate": ("Estimate", "Estimation"),
    "low": ("Interval from", "Intervalle de"), "high": ("to", "à"),
    "c_plot": ("{id}: mean of the outcome by group of units around the cut-off",
               "{id} : moyenne du résultat par groupe d'unités autour du seuil"),
    "score": ("Score", "Score"), "mean": ("Mean outcome", "Résultat moyen"), "units": ("Units", "Unités"),
    "side": ("Side", "Côté"), "entitled": ("entitled", "a droit"), 
    "not_entitled": ("not entitled", "n'a pas droit"),
    "c_synthetic": ("{id}: the treated places and the weighted average of comparison places",
                    "{id} : les lieux traités et la moyenne pondérée des lieux de comparaison"),
    "c_projection": ("{id}: the observed series and its projection from the earlier trend",
                     "{id} : la série observée et sa projection selon la tendance antérieure"),
    "observed": ("Observed", "Observé"), "synthetic": ("Weighted average", "Moyenne pondérée"),
    "projection": ("Projection", "Projection"), "difference": ("Difference", "Écart"),
    "when": ("Period", "Période"), "by_year": (" (means by year)", " (moyennes par année)"),
    "c_weights": ("{id}: comparison places and their weights",
                  "{id} : lieux de comparaison et leurs poids"),
    "place": ("Place", "Lieu"), "weight": ("Weight", "Poids"),
    "c_limits": ("{id}: the placebo test without the places fitted worst",
                 "{id} : le test placebo sans les lieux les moins bien ajustés"),
    "limit": ("Error before the start, at most this many times that of the treated places",
              "Erreur avant le début, au plus ce multiple de celle des lieux traités"),
    "p_value": ("p-value", "Valeur p"), "placebos": ("Comparisons", "Comparaisons"),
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
    "cluster-robust standard errors, corrected for few clusters by cohort":
        "erreurs types robustes par grappes, corrigées pour le petit nombre de grappes par cohorte",
    "robust bias-corrected interval, local quadratic at the same bandwidth":
        "intervalle robuste corrigé du biais, ajustement local quadratique de même fenêtre",
    "autoregressive errors, averaged over the strength of the autocorrelation":
        "erreurs autorégressives, moyenne sur l'intensité de l'autocorrélation",
}
IMPACT = ("impact_estimate", "impact_subgroup")


def t(key: str, lang: str, **values: object) -> str:
    found = T[key][0 if lang == "en" else 1]
    return found.format(**values) if values else found


def impact_findings(bundle: ExportBundle) -> list[dict[str, Any]]:
    return [f for f in bundle.findings if f["kind"] in IMPACT]


def figure(value: float | None) -> str:
    return "–" if value is None else f"{value:.3f}".rstrip("0").rstrip(".")


def _inference(method: str, lang: str) -> str:
    if lang != "fr":
        return method
    wild = re.fullmatch(r"wild cluster bootstrap, (\d+) draws, (\d+) clusters", method)
    if wild:
        return f"rééchantillonnage « wild » par grappes, {wild.group(1)} tirages, {wild.group(2)} grappes"
    one = re.fullmatch(r"placebo test over (\d+) untreated places", method)
    if one:
        return f"test placebo sur {one.group(1)} lieux non traités"
    sets = re.fullmatch(r"placebo test, (\d+) draws of (\d+) places among (\d+)", method)
    if sets:
        return f"test placebo, {sets.group(1)} tirages de {sets.group(2)} lieux parmi {sets.group(3)}"
    draws = re.fullmatch(r"randomisation test, (\d+) draws", method)
    return f"test de randomisation, {draws.group(1)} tirages" if draws else INFERENCE_FR.get(method, method)


def _condensed(points: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
    """Rows of the table next to a series: by period, or means by year when the series is long."""
    used = [p for p in points if p["used"] != "left_out"]
    if len(used) <= 26:
        return used, False
    out = []
    for year, used_as in dict.fromkeys((p["period"][:4], p["used"]) for p in used):
        rows = [p for p in used if p["period"][:4] == year and p["used"] == used_as]
        out.append({"period": year, "used": used_as,
                    **{k: sum(p[k] for p in rows) / len(rows)
                       for k in ("observed", "comparison", "difference")}})
    return out, True


def _series(report: Report, f: dict[str, Any], lang: str) -> None:
    """Observed series and comparison, then the weights and the stricter placebo tests."""
    series = f["robustness"].get("series")
    if series:
        kind = series["kind"]
        caption = t(f"c_{kind}", lang, id=f["id"])
        names = (t("observed", lang), t(kind, lang))
        drawing = charts.two_lines(series["points"], series["start"], label=caption, names=names)
        rows, by_year = _condensed(series["points"])
        report.add(Figure(drawing, caption, caption),
                   Table([t("when", lang), *names, t("difference", lang)],
                         [[p["period"], *(figure(p[k]) for k in ("observed", "comparison", "difference"))]
                          for p in rows], caption + (t("by_year", lang) if by_year else ""),
                         numeric_columns=[1, 2, 3]))
    if f["robustness"].get("weights"):
        report.add(Table([t("place", lang), t("weight", lang)],
                         [[w["place"], figure(w["weight"])] for w in f["robustness"]["weights"]],
                         t("c_weights", lang, id=f["id"]), numeric_columns=[1]))
    if f["robustness"].get("placebo_limits"):
        report.add(Table([t("limit", lang), t("p_value", lang), t("placebos", lang)],
                         [[figure(p["limit"]), figure(p["p_value"]), str(p["placebos"])]
                          for p in f["robustness"]["placebo_limits"]],
                         t("c_limits", lang, id=f["id"]), numeric_columns=[0, 1, 2]))


def _pictures(report: Report, f: dict[str, Any], lang: str) -> None:
    """The figure of a design, followed by the table it is drawn from."""
    rows = f["robustness"].get("event_study")
    if rows and len(rows) > 2:
        caption = t("c_event", lang, id=f["id"])
        drawing = charts.event_study(rows, label=caption, x_label=t("since", lang))
        cells = [[f"{r['period']:+d}" if r["period"] else "0",
                  *(figure(r[k]) for k in ("estimate", "low", "high", "treated_units"))] for r in rows]
        heads = [t(k, lang) for k in ("since", "estimate", "low", "high", "treated")]
        report.add(Figure(drawing, caption, caption),
                   Table(heads, cells, caption, count_columns=[4], numeric_columns=[0, 1, 2, 3, 4]))
    plot = f["robustness"].get("plot")
    if plot and plot["points"]:
        caption = t("c_plot", lang, id=f["id"])
        drawing = charts.cutoff_plot(plot["points"], plot["cutoff"], label=caption, x_label=plot["score"],
                                     sides=(t("entitled", lang), t("not_entitled", lang)))
        report.add(Figure(drawing, caption, caption),
                   Table([t(k, lang) for k in ("score", "side", "mean", "units")],
                         [[figure(p["score"]),
                           t("entitled" if p["entitled"] else "not_entitled", lang),
                           figure(p["mean"]), figure(p["units"])] for p in plot["points"]], caption,
                         count_columns=[3], numeric_columns=[0, 2, 3]))


def diagnostics_table(finding: str, diagnostics: list[dict[str, Any]], lang: str) -> Table:
    checks = []
    for d in diagnostics:
        name, limit = next(iter(d["threshold"].items()))
        verdict = t(d["verdict"], lang)
        if d["verdict"] == "fail" and d["on_fail"] == "warning":
            verdict += f" ({t('notice', lang)})"
        checks.append([(d["label"] or {"en": d["id"]}).get(lang) or (d["label"] or {"en": d["id"]})["en"],
                       figure(d["value"]), f"{t(name, lang)} {figure(limit)}", verdict])
    return Table([t("diagnostic", lang), t("value", lang), t("threshold", lang), t("verdict", lang)],
                 checks, t("c_checks", lang, id=finding), numeric_columns=[1])


def detail(report: Report, f: dict[str, Any], lang: str) -> None:
    """What an effect must be read with: what is estimated, diagnostics, figure, assumptions."""
    impact, stats = f["impact"], {s["name"]: s for s in f["statistics"]}
    pick = lambda text: text.get(lang) or text["en"]  # noqa: E731
    period = f" {t('to', lang)} ".join(v for v in impact["estimand"]["period"].values() if v)
    rows = [[t("estimand", lang), pick(impact["estimand"]["text"])], [t("period", lang), period],
            [t("inference", lang), _inference(impact["uncertainty"]["inference"]["method"], lang)],
            [t("plan", lang), t(f["plan"]["status"], lang)],
            *([t({"treated_units": "treated", "comparison_units": "comparison"}.get(name, name), lang),
               figure(stats[name]["value"])] for pair in COUNTS.values() for name in pair if name in stats)]
    note = impact["uncertainty"]["inference"].get("note")
    if note:
        rows.append([t("note", lang), pick(note)])
    for reference in impact["reference_estimates"]:
        value = next(s["value"] for s in f["statistics"] if s["id"] == reference["estimate"])
        rows.append([f"{t('references', lang)}{' :' if lang == 'fr' else ':'} {pick(reference['label'])}",
                     figure(value)])
    if impact["sensitivity"].get("text"):
        rows.append([t("sensitivity", lang), pick(impact["sensitivity"]["text"])])
    report.add(Table([t("item", lang), t("value", lang)], rows, t("c_effect", lang, id=f["id"])))
    report.add(diagnostics_table(f["id"], impact["diagnostics"], lang))
    _pictures(report, f, lang)
    _series(report, f, lang)
    if f["robustness"].get("balance"):
        report.add(Table([t("variable", lang), t("before", lang), t("after", lang)],
                         [[b["variable"], figure(b["before"]), figure(b["after"])]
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
        detail(report, f, lang)
    if not live:
        report.add(Paragraph(t("none", lang)))
    broken = [f for f in found if f["status"] == "not_credible"]
    if broken:
        report.add(Heading(t("h_not", lang), 3), Paragraph(t("not_note", lang), "note"))
        for f in broken:
            report.add(Paragraph(f"{f['id']}. {f['statement']['text'][lang]}"))
            detail(report, f, lang)
    add_deviations(report, bundle, lang)
    add_checklist(report, live, lang)


def add_deviations(report: Report, bundle: ExportBundle, lang: str) -> None:
    """Printed even when nothing departs from the plan."""
    report.add(Heading(t("h_deviations", lang)))
    if bundle.plan is not None:
        lock = bundle.plan["lock"]
        report.add(Paragraph(t("locked", lang, at=lock["at"], by=lock["by"], hash=lock["hash"][:16])))
    report.add(Bullets([f"{d['id']} ({d['at'][:10]}, {d['by']}): {d['what']}. {d['why']}"
                        for d in bundle.deviations]) if bundle.deviations else Paragraph(t("none", lang)))


def add_checklist(report: Report, found: list[dict[str, Any]], lang: str) -> None:
    """The reviewer's answers for each effect that was accepted."""
    rows = [[f["id"], CHECKLIST[item][lang], t(answer["answer"], lang)
             + (f". {answer['comment']}" if answer["comment"] else "")]
            for f in found for item, answer in ((f.get("review") or {}).get("checklist") or {}).items()]
    if rows:
        report.add(Heading(t("h_checklist", lang), 3),
                   Table([t("finding", lang), t("question", lang), t("answer", lang)], rows))
