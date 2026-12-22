"""A recommendation written by a person passes the checks that matter whoever writes it.

It rests on results that a reviewer accepted and that can support one; it states no effect that no
impact finding states; it labels nobody. The check that every figure stands in the findings is for text
that a model writes: a person may quote a figure of their own.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from polisight.core.pack import Pack
from polisight.llm.evidence import build_evidence
from polisight.llm.generate import rules_of
from polisight.llm.guardrails import check_item
from polisight.llm.schema import STATUS_NOTE, RecommendationItem

FOR_A_MODEL = {"figure_existence", "figure_attribution", "equity"}
WHOLE = 10_000_000  # tokens: one pack that holds every accepted finding


class RecommendationError(ValueError):
    """The recommendation cannot be recorded; the message says what to change."""


def check_written(doc: dict[str, Any], pack: Pack, *, title: str, text: str, rests_on: list[str],
                  language: str) -> None:
    """Raise when a recommendation written by a person cannot stand on the findings it names.
    `doc` is the reviewed findings of the run."""
    packs = build_evidence(doc, pack, "recommendations", language, context_tokens=WHOLE)
    if not packs:
        raise RecommendationError("no result of this run has been accepted yet: a recommendation rests on "
                                  "accepted results")
    try:
        item = RecommendationItem.model_validate({
            "title": title.strip(), "claims": [{"text": text.strip(), "cites": rests_on, "figures": []}],
            "recommendation": {
                "horizon": 1, "actor": "–", "rests_on": rests_on, "cost_and_legal_feasibility": "–",
                "robustness_of_finding": "conditional", "equity_incidence": "–",
                "status_note": STATUS_NOTE.get(language, STATUS_NOTE["en"])}})
    except ValidationError as exc:
        raise RecommendationError("a recommendation has a title, a text, and names at least one result"
                                  ) from exc
    found = [v for v in check_item(item, rules_of(packs[0], pack)) if v.check not in FOR_A_MODEL]
    if found:
        raise RecommendationError("; ".join(dict.fromkeys(v.message for v in found)))
