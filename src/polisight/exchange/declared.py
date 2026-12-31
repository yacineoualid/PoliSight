"""The declared part of a study: what a reviewer needs to judge its results, and nothing on its data.

A closed list. No source, no dataset, no rule on a variable, no correction, no list of names. An indicator
keeps its label and its unit; the name of its variable stays where the data are.
"""

from __future__ import annotations

from typing import Any

from polisight.core.pack import Pack

POLICY = ("title", "summary", "kind", "objectives", "intended_outcomes", "costs", "concurrent_events",
          "jurisdiction", "timing")


def _policy(pack: Pack) -> dict[str, Any]:
    policy = pack.policy.model_dump(mode="json")
    out = {name: policy[name] for name in POLICY if name in policy}
    if policy.get("applies_to"):
        covered = policy["applies_to"]
        entity = {k: covered["entity"][k] for k in ("id", "kind", "label") if k in covered["entity"]}
        out["applies_to"] = {"level": covered["level"], "entity": entity,
                             "eligibility": {"text": covered["eligibility"]["text"]}}
    assignment = policy["assignment"]
    if assignment.get("threshold"):
        assignment["threshold"]["running_variable"] = ""
    if assignment.get("randomisation"):
        assignment["randomisation"]["stratified_by"] = []
    return {**out, "assignment": assignment}


def declared(pack: Pack) -> dict[str, Any]:
    """In the form of a pack that `load_pack` opens as received."""
    evaluation = pack.evaluation.model_dump(mode="json")
    for indicator in evaluation["indicators"]:
        indicator |= {"dataset": "", "variable": indicator["id"]}
    for question in evaluation["questions"]:
        question["subgroups"] = []
    return {
        "schema_version": pack.schema_version, "id": pack.id, "version": pack.version, "title": pack.title,
        "unit": {k: pack.unit[k] for k in ("id", "label") if k in pack.unit},
        "policy": _policy(pack), "evaluation": evaluation,
        "economics": pack.economics.model_dump(mode="json"), "llm": pack.llm.model_dump(mode="json"),
        "review": pack.review.model_dump(mode="json"),
        "readings": pack.readings.model_dump(mode="json", by_alias=True),
        "privacy": {"profile": pack.privacy.profile, "min_cell": pack.privacy.min_cell}}
