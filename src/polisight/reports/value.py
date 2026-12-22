"""The parts of a report on what another rule would do, and on value for money.

A cost result that rests on an entered effect is a scenario. It is printed under its own heading,
apart from what this evaluation found.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from polisight.disclosure.export import ExportBundle
from polisight.disclosure.gate import OTHER
from polisight.reports import charts
from polisight.reports.effects import diagnostics_table, figure
from polisight.reports.effects import t as effect_text
from polisight.reports.model import Bullets, Figure, Heading, Paragraph, Report, Table

T: dict[str, tuple[str, str]] = {
    "h_rules": ("What another rule would do", "Ce que ferait une autre règle"),
    "rules_note": ("A static simulation applies each rule to the units recorded. Nobody changes what they "
    "do, "
                   "and no unit is listed.",
                   "Une simulation statique applique chaque règle aux unités enregistrées. Personne ne "
                   "change ce "
                   "qu'il fait, et aucune unité n'est citée."),
    "h_value": ("Value for money", "Rapport coût-résultat"),
    "value_note": ("Costs are related to an effect that a reviewer accepted. Every figure entered by hand is "
                   "listed with its source.",
                   "Les coûts sont rapportés à un effet qu'un relecteur a accepté. Chaque chiffre saisi est "
                   "donné "
                   "avec sa source."),
    "h_scenarios": ("Scenarios, not findings of this evaluation",
                    "Scénarios, et non constats de cette évaluation"),
    "scenario_note": ("The effect below was entered by hand. The result says what would follow if it held; "
    "it "
                      "supports no recommendation on value for money.",
                      "L'effet ci-dessous a été saisi. Le résultat dit ce qui suivrait s'il était exact ; il "
                      "n'appuie aucune recommandation sur le rapport coût-résultat."),
    "h_not": ("Not credible", "Non crédible"),
    "item": ("Item", "Élément"), "said": ("Value", "Valeur"),
    "rule_now": ("Current rule", "Règle en vigueur"), "rule_then": ("Rule simulated", "Règle simulée"),
    "who": ("Population covered", "Population couverte"), "take_up": ("Take-up used", "Taux de recours "
    "utilisé"),
    "observed": ("observed", "observé"), "assumed": ("entered assumption", "hypothèse saisie"),
    "full": ("everyone entitled takes part", "toute unité éligible participe"),
    "c_rule": ("{id}: what was simulated", "{id} : ce qui a été simulé"),
    "c_mix": ("{id}: who is entitled now, who would enter and who would leave, in % of each group",
              "{id} : qui a droit aujourd'hui, qui entrerait et qui sortirait, en % de chaque groupe"),
    "characteristic": ("Characteristic", "Caractéristique"), "category": ("Category", "Modalité"),
    "entitled_now": ("Entitled now", "Droit actuel"), "entrants": ("Would enter", "Entreraient"),
    "leavers": ("Would leave", "Sortiraient"), "other": ("other (grouped)", "autres (regroupés)"),
    "withheld": ("withheld", "non divulgué"),
    "c_years": ("{id}: costs by year, in {currency}", "{id} : coûts par année, en {currency}"),
    "year": ("Year", "Année"), "stated": ("As declared", "Déclaré"),
    "constant": ("In prices of {year}", "En prix de {year}"),
    "discounted": ("Discounted to {year}", "Actualisé en {year}"),
    "reached": ("Units reached", "Unités atteintes"),
    "c_entered": ("{id}: figures entered by hand", "{id} : chiffres saisis"),
    "figure": ("Figure", "Chiffre"), "source": ("Source", "Source"),
    "declared": ("declared by year", "déclaré par année"),
    "assumptions": ("Assumptions:", "Hypothèses :"),
    "not_valued": ("Not valued, and not zero:", "Non valorisé, et non nul :"),
}


def t(key: str, lang: str, **values: object) -> str:
    found = T[key][0 if lang == "en" else 1]
    return found.format(**values) if values else found


def _pick(text: dict[str, str], lang: str) -> str:
    return text.get(lang) or text.get("en", "")


def _title(f: dict[str, Any], lang: str) -> Heading:
    return Heading(f"{f['id']} ({effect_text(f['status'], lang)})", 3)


def _composition(report: Report, bundle: ExportBundle, f: dict[str, Any], lang: str) -> None:
    """Shares of each category among those entitled now, those who would enter and who would leave."""
    option = f["simulation"]["alternative"]["id"]
    for name, item in sorted(bundle.tables.items()):
        if not name.startswith("simulation_composition_") or option not in set(item.table["alternative"]):
            continue
        table = item.table[item.table["alternative"] == option]
        groups = [g for g in ("entitled_now", "entrants", "leavers")
                  if (pd.to_numeric(table.loc[table["group"] == g, "n"], errors="coerce") != 0).any()]
        cells: dict[tuple[str, str], dict[str, str]] = {}
        for row in table.to_dict("records"):
            value = row["share_pct"]
            cells.setdefault((str(row["variable"]), str(row["category"])), {})[str(row["group"])] = (
                t("withheld", lang) if pd.isna(value) else f"{float(value):.1f}")
        rows = [[variable, t("other", lang) if category == OTHER else category,
                 *(by.get(g, "–") for g in groups)] for (variable, category), by in cells.items()]
        heads = [t("characteristic", lang), t("category", lang), *(t(g, lang) for g in groups)]
        report.add(Table(heads, rows, t("c_mix", lang, id=f["id"]),
                         numeric_columns=list(range(2, 2 + len(groups)))))
        return


def simulation(report: Report, bundle: ExportBundle, f: dict[str, Any], lang: str) -> None:
    block = f["simulation"]
    used = block["take_up"]
    share = f"{100 * used['value']:.1f} % ({t(used['source'], lang)}" + (
        f", {used['origin']})" if used.get("origin") else ")")
    report.add(Table([t("item", lang), t("said", lang)], [
        [t("rule_now", lang), _pick(block["current"], lang)],
        [t("rule_then", lang), _pick(block["alternative"]["rule"], lang)],
        [t("who", lang), _pick(block["population"], lang)], [t("take_up", lang), share]],
        t("c_rule", lang, id=f["id"])))
    _composition(report, bundle, f, lang)
    report.add(diagnostics_table(f["id"], block["diagnostics"], lang))
    report.add(Paragraph(t("assumptions", lang)), Bullets([_pick(a, lang) for a in block["assumptions"]]))


def cost(report: Report, f: dict[str, Any], lang: str) -> None:
    block = f["cost"]
    caption = t("c_years", lang, id=f["id"], currency=block["currency"])
    years = block["years"]
    top = max((y["discounted"] for y in years), default=0.0)
    if len(years) > 1 and top > 0:
        drawing = charts.horizontal_bars([(str(y["year"]), y["discounted"]) for y in years], label=caption,
                                         maximum=top, digits=0)
        report.add(Figure(drawing, caption, caption))
    heads = [t("year", lang), t("stated", lang), t("constant", lang, year=block["price_year"]),
             t("discounted", lang, year=block["base_year"]), t("reached", lang)]
    rows = []
    for y in years:
        money = [f"{y[k]:,.0f}".replace(",", " ") for k in ("stated", "constant", "discounted")]
        reached = t("withheld", lang) if y["reached"] is None else figure(y["reached"])
        rows.append([str(y["year"]), *money, reached])
    report.add(Table(heads, rows, caption, count_columns=[4], numeric_columns=[1, 2, 3, 4]))
    entered = [[_pick(e["what"], lang), t("declared", lang) if e["value"] is None else figure(e["value"]),
                e["source"] or "–"] for e in block["entered"]]
    report.add(Table([t("figure", lang), t("said", lang), t("source", lang)], entered,
                     t("c_entered", lang, id=f["id"]), numeric_columns=[1]))
    report.add(diagnostics_table(f["id"], block["diagnostics"], lang))
    report.add(Paragraph(t("assumptions", lang)), Bullets([_pick(a, lang) for a in block["assumptions"]]))
    if block["not_valued"]:
        report.add(Paragraph(t("not_valued", lang)), Bullets([_pick(n, lang) for n in block["not_valued"]]))


def add_value(report: Report, bundle: ExportBundle, lang: str, *, rules: bool = True) -> None:
    """Simulations, then cost results, then scenarios. A run without any leaves the report unchanged.
    With `rules=False` the simulations are left out: a report by question has them under their question."""
    live, broken = {"candidate", "validated"}, {"not_credible"}
    simulated = [f for f in bundle.findings if f["kind"] == "simulation_result"]
    costed = [f for f in bundle.findings if f["kind"] == "cost_result"]
    parts = (("h_rules", "rules_note", simulated if rules else []),
             ("h_value", "value_note", [f for f in costed if f["cost"]["basis"] == "finding"]),
             ("h_scenarios", "scenario_note", [f for f in costed if f["cost"]["basis"] == "assumption"]))
    for heading, note, found in parts:
        shown = [f for f in found if f["status"] in live | broken]
        if not shown:
            continue
        report.add(Heading(t(heading, lang)), Paragraph(t(note, lang), "note"))
        for f in sorted(shown, key=lambda f: f["status"] in broken):
            title = _title(f, lang) if f["status"] in live else Heading(f"{f['id']} ({t('h_not', lang)})", 3)
            report.add(title, Paragraph(f["statement"]["text"][lang]))
            if f["kind"] == "simulation_result":
                simulation(report, bundle, f, lang)
            else:
                cost(report, f, lang)
