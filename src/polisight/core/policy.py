"""Policy intake: what the policy is, whom it applies to, when, and how treatment is assigned.

Every field is declared by the evaluator (docs/SPEC_PHASE2.md, section 3.2). `undeclared`
is a valid answer and is read as "unknown", never as a guess.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, model_validator

from polisight.core.economics import Uncertain
from polisight.core.rules import Eligibility

Text = dict[str, str]  # language code -> wording
Mechanism = Literal[
    "randomised",
    "threshold",
    "phased_rollout",
    "application_and_selection",
    "place_based",
    "universal",
    "undeclared",
]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AppliesTo(_Model):
    level: Literal["unit", "place", "everyone"]
    entity: dict[str, Any] = {}
    eligibility: Eligibility = Eligibility()


class Phase(_Model):
    id: str
    start: date
    covers: Text = {}


class Timing(_Model):
    announced: date | None = None
    start: date | None = None
    phases: list[Phase] = []
    end: date | None = None

    @model_validator(mode="after")
    def _ordered(self) -> Timing:
        if self.start and self.end and self.end < self.start:
            raise ValueError("the policy ends before it starts")
        if self.start and self.announced and self.announced > self.start:
            raise ValueError("the policy is announced after it starts")
        ids = [phase.id for phase in self.phases]
        if len(ids) != len(set(ids)):
            raise ValueError("phase identifiers must be unique")
        return self


class Randomisation(_Model):
    level: Literal["unit", "cluster"]
    compliance: Literal["full", "partial"] = "full"
    stratified_by: list[str] = []


class Threshold(_Model):
    running_variable: str
    cutoff: float
    side: Literal["below", "above"]
    cutoff_included: bool = True  # a unit exactly at the cut-off is on the treated side
    compliance: Literal["full", "partial"] = "full"
    shared_with: list[Text] = []  # other rules that change at the same cut-off


class Rollout(_Model):
    level: Literal["place", "unit"]
    order_decided_by: Literal["lottery", "criteria", "convenience", "unknown"] = "unknown"


class Selection(_Model):
    criteria_recorded: bool = False
    scores_recorded: bool = False


class Assignment(_Model):
    mechanism: Mechanism = "undeclared"
    randomisation: Randomisation | None = None
    threshold: Threshold | None = None
    rollout: Rollout | None = None
    selection: Selection | None = None

    @model_validator(mode="after")
    def _detail_matches(self) -> Assignment:
        needs = {"randomised": self.randomisation, "threshold": self.threshold}
        for mechanism, detail in needs.items():
            if self.mechanism == mechanism and detail is None:
                raise ValueError(f"assignment `{mechanism}` needs its detail section")
        return self


class Objective(_Model):
    id: str
    text: Text


class IntendedOutcome(_Model):
    id: str
    text: Text
    direction: Literal["increase", "decrease"]
    objective: str | None = None


class CostItem(_Model):
    id: str
    label: Text
    kind: Literal["budget", "compliance", "opportunity"] = "budget"
    by_year: dict[int, float]
    # Money of each year (`current`: a price index is then needed), or of the price year already.
    prices: Literal["constant", "current"] = "constant"
    factor: Uncertain | None = None  # how sure the amounts are: a multiplier around 1
    source: dict[str, Any] = {}


class Costs(_Model):
    currency: str
    price_year: int
    items: list[CostItem] = []


class ConcurrentEvent(_Model):
    date: date
    text: Text


class PolicySpec(_Model):
    title: Text = {}
    summary: Text = {}
    kind: Literal[
        "programme", "regulation", "tax_or_transfer", "investment", "information", "service", "undeclared"
    ] = "undeclared"
    applies_to: AppliesTo | None = None
    timing: Timing = Timing()
    assignment: Assignment = Assignment()
    objectives: list[Objective] = []
    intended_outcomes: list[IntendedOutcome] = []
    costs: Costs | None = None
    concurrent_events: list[ConcurrentEvent] = []
    instruments: list[Any] = []
    actors: list[Any] = []
    jurisdiction: str | None = None

    @model_validator(mode="after")
    def _references(self) -> PolicySpec:
        objectives = [o.id for o in self.objectives]
        outcomes = [o.id for o in self.intended_outcomes]
        for ids, what in ((objectives, "objective"), (outcomes, "intended outcome")):
            if len(ids) != len(set(ids)):
                raise ValueError(f"{what} identifiers must be unique")
        unknown = sorted({o.objective for o in self.intended_outcomes if o.objective} - set(objectives))
        if unknown:
            raise ValueError(f"intended outcomes point at undeclared objectives: {unknown}")
        return self

    def undeclared(self) -> list[str]:
        """Intake fields left empty: what the design advisor will have to treat as unknown."""
        missing = []
        if self.kind == "undeclared":
            missing.append("kind")
        if self.applies_to is None:
            missing.append("applies_to")
        if self.timing.start is None:
            missing.append("timing.start")
        if self.assignment.mechanism == "undeclared":
            missing.append("assignment.mechanism")
        if not self.objectives:
            missing.append("objectives")
        if not self.intended_outcomes:
            missing.append("intended_outcomes")
        if self.costs is None:
            missing.append("costs")
        return missing
