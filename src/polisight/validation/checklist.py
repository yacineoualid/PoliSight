"""What a reviewer answers before accepting an effect (docs/SPEC_PHASE2.md, section 9.11).

The answers are stored with the decision and printed in the methods annex. A "no" does
not block acceptance; it is recorded and shown.
"""

from __future__ import annotations

from typing import Any

ANSWERS = ("yes", "no", "not_applicable")
CHECKLIST: dict[str, dict[str, str]] = {
    "estimand": {
        "en": "Is what was estimated what the question asks for?",
        "fr": "Ce qui a été estimé est-il ce que demande la question ?"},
    "assignment": {
        "en": "Is the assignment described in the intake what actually happened?",
        "fr": "L'affectation décrite dans la fiche est-elle ce qui s'est réellement passé ?"},
    "assumptions": {
        "en": "Is every assumption plausible, given what is known outside the data?",
        "fr": "Chaque hypothèse est-elle plausible, compte tenu de ce que l'on sait hors des données ?"},
    "diagnostics": {
        "en": "Do the diagnostics pass, and is what they cannot show understood?",
        "fr": "Les diagnostics sont-ils satisfaits, et ce qu'ils ne peuvent pas montrer est-il compris ?"},
    "precision": {
        "en": "Is the estimate read together with its interval and the smallest detectable effect?",
        "fr": "L'estimation est-elle lue avec son intervalle et le plus petit effet détectable ?"},
    "deviations": {
        "en": "Was the analysis run as the locked plan states?",
        "fr": "L'analyse a-t-elle été menée comme l'indique le plan verrouillé ?"},
    "wording": {
        "en": "Is the wording of the statement faithful to the interval?",
        "fr": "La formulation du constat est-elle fidèle à l'intervalle ?"},
}


def checklist_problems(answers: dict[str, Any]) -> list[str]:
    """Items not answered, or answered with something else than the three allowed answers."""
    return [item for item in CHECKLIST
            if not isinstance(answers.get(item), dict) or answers[item].get("answer") not in ANSWERS]


def clean(answers: dict[str, Any]) -> dict[str, dict[str, str]]:
    return {item: {"answer": str(answers[item]["answer"]),
                   "comment": str(answers[item].get("comment") or "").strip()[:500]} for item in CHECKLIST}
