"""Verdict on a design that a plug-in provides.

The decision table judges the designs that PoliSight ships. For another design it can only check what the
plug-in declares: the shape and roles of the data, and the ways of assigning a policy that it supports.
It is then feasible at best on conditions, never feasible outright: nobody has written rows for it.
"""

from __future__ import annotations

from typing import Any

from polisight.advisor.table import DESIGNS
from polisight.core.pack import Pack
from polisight.methods.spec import MethodSpec

KNOWN = frozenset(d.id for d in DESIGNS)


def assignment_problem(spec: MethodSpec, pack: Pack) -> dict[str, str] | None:
    """Why the way the policy is assigned rules the design out, or None."""
    mechanism = pack.policy.assignment.mechanism
    if not spec.assignment or mechanism in spec.assignment:
        return None
    return {"en": f"The design is declared for policies assigned by: {', '.join(sorted(spec.assignment))}. "
                  f"The intake says: {mechanism}.",
            "fr": f"Le plan est déclaré pour les modes d'attribution : {', '.join(sorted(spec.assignment))}. "
                  f"La fiche indique : {mechanism}."}


def plugin_designs(pack: Pack, methods: Any) -> list[dict[str, Any]]:
    """One entry of the advice for each registered method that the table does not know."""
    from polisight.methods.registry import applicable

    out = []
    for spec in methods.specs() if methods is not None else []:
        if spec.id in KNOWN:
            continue
        usable, reason, datasets = applicable(spec, pack)
        wrong = assignment_problem(spec, pack)
        verdict, row = ("N", "P1") if not usable else ("N", "P2") if wrong else ("C", "P3")
        said = {"P1": {"en": f"The data declared do not fit: {reason}.",
                       "fr": "Les données déclarées ne conviennent pas : la forme ou les rôles demandés "
                             "manquent."},
                "P2": wrong or {},
                "P3": {"en": "The data and the assignment are those the plug-in declares.",
                       "fr": "Les données et le mode d'attribution sont ceux que déclare l'extension."}}[row]
        title = dict(spec.title)
        out.append({
            "design": spec.id, "title": {"en": title["en"], "fr": title.get("fr", title["en"])},
            "dataset": datasets[0] if datasets else "", "verdict": verdict, "row": row, "reason": said,
            "remedy": {}, "rank": 0, "method_registered": True, "answers": sorted(spec.answers),
            "conditions": [] if verdict == "N" else [{"row": "P4", "text": {
                "en": f"This design comes from a plug-in ({methods.provider(spec.id)}). No row of the "
                      "decision table judges it: check its assumptions with its author.",
                "fr": f"Ce plan vient d'une extension ({methods.provider(spec.id)}). Aucune ligne de la "
                      "table de décision ne le juge : vérifiez ses hypothèses avec son auteur."}}]})
    return out
