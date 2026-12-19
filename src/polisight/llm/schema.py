"""Output schemas of the generation tasks (docs/SPEC.md, section 5.4).

Every text the model writes sits in a claim that cites the findings it rests on. The
JSON schema of each task is sent to the server as the response format, and the answer
is validated again here.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TASKS = ("segment_naming", "narration", "contrast", "implications", "recommendations", "limits",
         "expert_questions", "qa")
# `setup_suggestion` (section 9.3) needs the value summaries of the study set-up screen: milestone 5.

STATUS_NOTE = {"en": "informed orientation, not a prescription",
               "fr": "orientation éclairée par les données, non une prescription"}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Claim(_Model):
    text: str = Field(min_length=1)
    cites: list[str] = []      # identifiers of findings (or of limits) of the evidence pack
    figures: list[str] = []    # identifiers of the statistics quoted in the text


class RecommendationFields(_Model):
    horizon: Literal[1, 2, 3]
    actor: str = Field(min_length=1)
    rests_on: list[str] = Field(min_length=1)
    cost_and_legal_feasibility: str = Field(min_length=1)
    dependencies: list[str] = []
    robustness_of_finding: Literal["resistant", "bounded", "conditional"]
    equity_incidence: str = Field(min_length=1)
    status_note: str = Field(min_length=1)


class _Item(_Model):
    def units(self) -> list[tuple[str, list[str]]]:
        """Every text of the item with the identifiers it may draw figures from."""
        raise NotImplementedError

    def claims_list(self) -> list[Claim]:
        return list(getattr(self, "claims", []))

    def cited(self) -> list[str]:
        return sorted({c for claim in self.claims_list() for c in claim.cites})

    def all_text(self) -> str:
        return "\n".join(text for text, _ in self.units())


class InsightItem(_Item):
    title: str = ""
    claims: list[Claim] = Field(min_length=1)

    def units(self) -> list[tuple[str, list[str]]]:
        out = [(c.text, c.cites) for c in self.claims]
        return out + ([(self.title, self.cited())] if self.title else [])


class NamingItem(_Item):
    segment: str = Field(min_length=1)
    name: str = Field(min_length=1)
    claims: list[Claim] = Field(min_length=1)

    def units(self) -> list[tuple[str, list[str]]]:
        return [(c.text, c.cites) for c in self.claims] + [(self.name, self.cited())]


class ContrastItem(_Item):
    aggregate_view: Claim
    structural_view: Claim

    def claims_list(self) -> list[Claim]:
        return [self.aggregate_view, self.structural_view]

    def units(self) -> list[tuple[str, list[str]]]:
        return [(c.text, c.cites) for c in self.claims_list()]


class ImplicationItem(InsightItem):
    pass


class RecommendationItem(_Item):
    title: str = Field(min_length=1)
    claims: list[Claim] = Field(min_length=1)
    recommendation: RecommendationFields

    def cited(self) -> list[str]:
        return sorted(set(super().cited()) | set(self.recommendation.rests_on))

    def units(self) -> list[tuple[str, list[str]]]:
        r = self.recommendation
        side = [self.title, r.actor, r.cost_and_legal_feasibility, r.equity_incidence, r.status_note]
        return [(c.text, c.cites) for c in self.claims] + [(text, self.cited()) for text in side]


class LimitItem(_Item):
    limit_id: str = Field(min_length=1)
    claims: list[Claim] = Field(min_length=1)

    def units(self) -> list[tuple[str, list[str]]]:
        return [(c.text, c.cites) for c in self.claims]


class QuestionItem(_Item):
    question: Claim
    readings: list[str] = Field(min_length=2)

    def claims_list(self) -> list[Claim]:
        return [self.question]

    def units(self) -> list[tuple[str, list[str]]]:
        return [(self.question.text, self.question.cites),
                *[(reading, self.question.cites) for reading in self.readings]]


class AnswerItem(InsightItem):
    pass


ITEMS: dict[str, type[_Item]] = {
    "segment_naming": NamingItem, "narration": InsightItem, "contrast": ContrastItem,
    "implications": ImplicationItem, "recommendations": RecommendationItem, "limits": LimitItem,
    "expert_questions": QuestionItem, "qa": AnswerItem,
}


def item_model(task: str) -> type[_Item]:
    return ITEMS[task]


def output_schema(task: str) -> dict[str, Any]:
    """JSON schema of the answer to a task: an object with a list of items."""
    item = item_model(task).model_json_schema()
    definitions = item.pop("$defs", {})
    schema: dict[str, Any] = {
        "type": "object", "additionalProperties": False, "required": ["items"],
        "properties": {"items": {"type": "array", "items": item}},
    }
    if definitions:
        schema["$defs"] = definitions
    return schema
