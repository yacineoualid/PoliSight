"""In the report: the theory of change with the evidence that a reviewer accepted, and what is known of each
step.

A study in which nobody has placed evidence, and which asks no question on how the policy works, keeps the
theory as it was declared (`questions.add_policy`).
"""

from __future__ import annotations

from typing import Any

from polisight.core.evaluation import LEVELS, MECHANISM, TheoryOfChange, link_id
from polisight.core.pack import Pack
from polisight.evaluation.theory import STATES, View
from polisight.readings.how import reason
from polisight.readings.rules import mentions, pick
from polisight.reports import charts
from polisight.reports.model import Bullets, Figure, Heading, Paragraph, Report, Table

T: dict[str, tuple[str, str]] = {
    "h_theory": ("Theory of change, and what documents it", "Théorie du changement, et ce qui l'étaye"),
    "note": ("How the policy is expected to work, as declared by the evaluators, and how well each step is "
             "documented. "
             "It does not measure an effect of the policy.",
             "La façon dont la politique est censée agir, telle que les évaluateurs l'ont déclarée, et à "
             "quel point "
             "chaque étape est étayée. Cela ne mesure pas un effet de la politique."),
    "c_links": ("Each link, its assumption and its evidence. The links that nobody has examined come first",
                "Chaque lien, son hypothèse et ses éléments. Les liens que personne n'a examinés viennent "
                "en tête"),
    "c_steps": ("What the study holds on each step", "Ce que l'étude contient sur chaque étape"),
    "c_factors": ("Factors outside the policy", "Facteurs extérieurs à la politique"),
    "from": ("From", "De"), "to": ("To", "Vers"), "assumption": ("Assumption", "Hypothèse"),
    "state": ("State", "État"), "evidence": ("Accepted evidence", "Éléments validés"),
    "step": ("Step", "Étape"), "level": ("Level", "Niveau"), "known": ("What is known", "Ce que l'on sait"),
    "results": ("Results", "Résultats"), "factor": ("Factor", "Facteur"),
    "supported": ("Documented by accepted evidence", "Étayé par des éléments validés"),
    "contradicted": ("Accepted evidence goes against it", "Des éléments validés vont à son encontre"),
    "mixed": ("Accepted evidence points both ways", "Des éléments validés vont dans les deux sens"),
    "unsettled": ("Examined, and not settled", "Examiné, sans conclusion"),
    "unexamined": ("Nobody has examined it", "Personne ne l'a examiné"),
    "f_supported": ("Accepted evidence says that it counts", "Des éléments validés indiquent qu'il joue"),
    "f_contradicted": ("Accepted evidence says that it does not count",
                       "Des éléments validés indiquent qu'il ne joue pas"),
    "f_mixed": ("Accepted evidence points both ways", "Des éléments validés vont dans les deux sens"),
    "f_unsettled": ("Examined, and not settled", "Examiné, sans conclusion"),
    "f_unexamined": ("Nobody has examined it", "Personne ne l'a examiné"),
    "s_supports": ("For it", "En sa faveur"), "s_against": ("Against it", "À son encontre"),
    "s_unsettled": ("Without settling it", "Sans conclure"),
    "measured": ("an effect was detected", "un effet a été détecté"),
    "undetected": ("no effect was detected", "aucun effet n'a été détecté"),
    "described": ("described only", "décrit seulement"),
    "not_credible": ("no credible result", "aucun résultat crédible"),
    "unmeasured": ("not measured", "non mesuré"),
    "l_input": ("Inputs", "Moyens"), "l_activity": ("Activities", "Activités"),
    "l_output": ("Outputs", "Réalisations"), "l_outcome": ("Outcomes", "Résultats"),
    "l_impact": ("Impacts", "Impacts"),
    "alone": ("Accepted by the person who placed it, without another reader: {ids}.",
              "Validé par la personne qui l'a placé, sans autre lecteur : {ids}."),
}


def t(key: str, lang: str, **values: object) -> str:
    found = T[key][0 if lang == "en" else 1]
    return found.format(**values) if values else found


def shows_evidence(pack: Pack, view: View) -> bool:
    theory = pack.evaluation.theory_of_change
    asked = any(q.type == MECHANISM for q in pack.evaluation.questions)
    return bool(theory.links) and (view.examined or asked)


def _evidence(target: str, view: View, findings: dict[str, dict[str, Any]], lang: str) -> str:
    colon = " : " if lang == "fr" else ": "
    return " ".join(f"{t(f's_{e.says}', lang)}{colon}{reason(e, lang)} "
                    f"{mentions([e.finding], findings, lang)}" for e in view.on(target)) or "–"


def add_theory(report: Report, theory: TheoryOfChange, view: View, found: list[dict[str, Any]],
               lang: str) -> None:
    findings = {f["id"]: f for f in found}
    said = {node.id: pick(node.text, lang) for node in theory.nodes}
    states = {(k.source, k.target): view.links[link_id(k)] for k in theory.links}
    columns = [(t(f"l_{level}", lang), [(n.id, said[n.id]) for n in theory.nodes if n.level == level])
               for level in LEVELS]
    caption = t("h_theory", lang)
    drawing = charts.theory_of_change(columns, list(states), label=caption, states=states,
                                      words={s: t(s, lang) for s in STATES})
    links = sorted(theory.links, key=lambda k: STATES.index(states[k.source, k.target]))
    rows = [[f"{k.source}. {said[k.source]}", f"{k.target}. {said[k.target]}",
             pick(k.assumption, lang) or "–", t(states[k.source, k.target], lang),
             _evidence(link_id(k), view, findings, lang)] for k in links]
    report.add(Heading(caption, 3), Paragraph(t("note", lang), "note"), Figure(drawing, caption, caption),
               Table([t(k, lang) for k in ("from", "to", "assumption", "state", "evidence")], rows,
                     t("c_links", lang)))
    steps = [[f"{n.id}. {said[n.id]}", t(f"l_{n.level}", lang), t(view.steps[n.id]["state"], lang),
              ", ".join(view.steps[n.id]["findings"]) or "–"] for n in theory.nodes]
    report.add(Table([t(k, lang) for k in ("step", "level", "known", "results")], steps, t("c_steps", lang)))
    if theory.external_factors:
        report.add(Table([t(k, lang) for k in ("factor", "state", "evidence")], [
            [pick(f.text, lang), t(f"f_{view.factors[f.id]}", lang), _evidence(f.id, view, findings, lang)]
            for f in theory.external_factors], t("c_factors", lang)))
    if view.alone:
        report.add(Bullets([t("alone", lang, ids=", ".join(view.alone))]))
