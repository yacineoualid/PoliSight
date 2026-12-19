"""Findings: the unit of result that PoliSight reports (docs/SPEC.md, section 5.2).

A finding is a deterministic statement backed by statistics, each with the
counts it rests on. A result becomes a validated finding only after four
filters: statistical validity, robustness, interpretability, expert review.
Rejected structures and method artefacts are kept, with their reason.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

FilterState = Literal["pass", "fail", "pending", "not_assessed", "accepted", "amended", "rejected"]
Status = Literal["candidate", "validated", "rejected", "artefact"]
Function = Literal["allocation", "steering", "vigilance", "accountability"]
PASSING = {"pass", "accepted", "amended", "not_assessed"}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Statistic(_Model):
    id: str
    name: str
    value: float | None
    unit: str = ""
    group: str = ""
    numerator_n: int | None = None
    denominator_n: int | None = None
    suppressed: bool = False


class FilterResult(_Model):
    status: FilterState
    evidence: list[str] = []
    decided_by: str = "pipeline"


class Filters(_Model):
    statistical: FilterResult
    robustness: FilterResult
    interpretability: FilterResult
    expert: FilterResult = FilterResult(status="pending", decided_by="")


class Finding(_Model):
    schema_version: int = 1
    id: str
    study_id: str
    run_id: str
    kind: str
    status: Status
    functions: list[Function]
    statement: dict[str, Any]
    subject: dict[str, Any] = {}
    statistics: list[Statistic] = []
    robustness: dict[str, Any] = {}
    filters: Filters
    reason: str = ""
    limits: list[str] = []
    expert_questions: list[str] = []
    disclosure: dict[str, Any] = {}
    provenance: dict[str, Any] = {}


def resolve_status(kind: str, filters: Filters) -> Status:
    """Status of a result from its filters.

    A method artefact is reported as such. A result that fails a filter is rejected.
    A result is validated only when the expert has accepted or amended it; until then
    it is a candidate, whatever the first three filters say.
    """
    if kind == "method_artefact":
        return "artefact"
    states = [filters.statistical.status, filters.robustness.status,
              filters.interpretability.status, filters.expert.status]
    if any(s in {"fail", "rejected"} for s in states):
        return "rejected"
    if filters.expert.status in {"accepted", "amended"} and all(s in PASSING for s in states[:3]):
        return "validated"
    return "candidate"


class StatisticBuilder:
    """Builds the statistics of one finding and applies the minimum cell rule.

    A statistic that rests on fewer units than the minimum cell is withheld: its value
    and its numerator are removed and it is marked as suppressed.
    """

    def __init__(self, finding_id: str, min_cell: int) -> None:
        self.finding_id = finding_id
        self.min_cell = min_cell
        self.items: list[Statistic] = []

    def add(self, name: str, value: float | None, *, unit: str = "", group: str = "",
            numerator_n: int | None = None, denominator_n: int | None = None,
            digits: int = 3) -> Statistic:
        small_numerator = numerator_n is not None and 0 < numerator_n < self.min_cell
        small_denominator = denominator_n is not None and denominator_n < self.min_cell
        # A complement under the minimum cell would reveal the same small group.
        small_complement = (numerator_n is not None and denominator_n is not None
                            and 0 < denominator_n - numerator_n < self.min_cell)
        suppressed = small_numerator or small_denominator or small_complement
        missing = value is None or value != value
        item = Statistic(
            id=f"{self.finding_id}.s{len(self.items) + 1}",
            name=name,
            value=None if suppressed or missing else round(float(value), digits),  # type: ignore[arg-type]
            unit=unit,
            group=group,
            numerator_n=None if suppressed else numerator_n,
            denominator_n=None if small_denominator else denominator_n,
            suppressed=suppressed,
        )
        self.items.append(item)
        return item

    def disclosure(self) -> dict[str, Any]:
        return {"min_cell": self.min_cell, "checked": True,
                "suppressed": [s.id for s in self.items if s.suppressed]}
