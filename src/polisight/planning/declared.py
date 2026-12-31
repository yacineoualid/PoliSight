"""What an evaluator declares before there are data: expected files, figures with their source, versions."""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from polisight.core.datasets import ROLES
from polisight.core.economics import EconomicsSpec
from polisight.core.evaluation import EvaluationSpec
from polisight.core.policy import Assignment, PolicySpec

Text = dict[str, str]
NAME = r"^[a-z][a-z0-9_]{0,49}$"
Shape = Literal["register", "unit_panel", "place_panel", "time_series", "survey", "contributions",
                "documents"]
# The names of the engine for the shapes that a person chooses from.
SHAPES = {"register": "unit_cross_section", "contributions": "qualitative_corpus",
          "documents": "document_corpus"}
PERIODIC = ("unit_panel", "place_panel", "time_series")
MAX_VERSIONS = 4


class PlanningError(ValueError):
    """What is declared does not hold together. The message says what to change."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Figure(_Model):
    """A figure entered by the evaluator: a value or a range, and where it comes from. PoliSight proposes
    none."""

    value: float | None = None
    low: float | None = None
    high: float | None = None
    source: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def _complete(self) -> Figure:
        if (self.value is None) == (self.low is None and self.high is None):
            raise ValueError("a figure is a value, or a range with its two ends")
        if self.value is None and (self.low is None or self.high is None or self.low > self.high):
            raise ValueError("a range gives its lowest and its highest figure")
        if not self.source.strip():
            raise ValueError("a figure says where it comes from")
        return self

    def ends(self) -> tuple[float, float]:
        if self.value is not None:
            return self.value, self.value
        assert self.low is not None and self.high is not None
        return self.low, self.high

    def points(self) -> list[float]:
        low, high = self.ends()
        return [low] if low == high else [low, (low + high) / 2, high]


class Record(_Model):
    """Something that a file will hold about each row."""

    name: str = Field(pattern=NAME)
    label: Text = {}
    role: str
    when: Literal["before", "policy", "after", "both"] = "before"

    @model_validator(mode="after")
    def _known(self) -> Record:
        if self.role not in ROLES:
            raise ValueError(f"unknown role `{self.role}`")
        return self


class Expected(_Model):
    """A file that does not exist yet, or that nobody has received yet."""

    id: str = Field(pattern=NAME)
    shape: Shape
    description: str = Field(default="", max_length=300)
    holder: str = Field(default="", max_length=200)  # who has it, or will collect it
    available: str = Field(default="", max_length=100)  # when, in words or as a date
    inside: int | None = Field(default=None, ge=0)  # units or places that the policy will reach
    outside: int | None = Field(default=None, ge=0)  # and that it will not
    groups_inside: int | None = Field(default=None, ge=0)  # schools, offices: when a whole group enters
    groups_outside: int | None = Field(default=None, ge=0)
    frequency: Literal["year", "quarter", "month", "week", "day"] | None = None
    before: int | None = Field(default=None, ge=0)  # periods before the first entry
    after: int | None = Field(default=None, ge=0)
    waves: int = Field(default=1, ge=1, le=50)  # dates of entry
    leave: bool = False  # units may leave the policy
    near: int | None = Field(default=None, ge=0)  # units close to the threshold, on the smaller side
    graded: bool = False  # the score takes many values
    records: list[Record] = []

    @model_validator(mode="after")
    def _consistent(self) -> Expected:
        names = [r.name for r in self.records]
        if len(names) != len(set(names)):
            raise ValueError(f"`{self.id}`: two records have the same name")
        if self.waves > 1 and self.after is not None and self.waves > self.after:
            raise ValueError(f"`{self.id}`: there are more dates of entry than periods after the first")
        return self

    def named(self, role: str, *when: str) -> list[Record]:
        return [r for r in self.records if r.role == role and (not when or r.when in when)]


class Size(_Model):
    """What the size of the study rests on, for one outcome."""

    indicator: str
    kind: Literal["mean", "share"]
    level: Figure | None = None  # a share, 0 to 1, without the policy
    spread: Figure | None = None  # standard deviation between units
    matters: Figure | None = None  # the smallest effect that would matter to the decision
    take_up: Figure | None = None  # share of those entitled who take part, 0 to 1
    loss: Figure | None = None  # share of units lost before the outcome is measured
    alike_in_group: Figure | None = None  # correlation between two units of one group
    alike_next: Figure | None = None  # correlation of a unit with itself, one period later
    alike_far: Figure | None = None  # and many periods later

    @model_validator(mode="after")
    def _bounds(self) -> Size:
        for name in ("level", "take_up", "loss", "alike_in_group", "alike_next", "alike_far"):
            figure = getattr(self, name)
            if figure is not None and not (0 <= figure.ends()[0] and figure.ends()[1] <= 1):
                raise ValueError(f"{self.indicator}: `{name}` lies between 0 and 1")
        for name in ("spread", "matters"):
            figure = getattr(self, name)
            if figure is not None and figure.ends()[0] <= 0:
                raise ValueError(f"{self.indicator}: `{name}` is above zero")
        if self.take_up is not None and self.take_up.ends()[0] == 0:
            raise ValueError(f"{self.indicator}: somebody has to take part")
        if self.loss is not None and self.loss.ends()[1] >= 1:
            raise ValueError(f"{self.indicator}: not everybody can be lost")
        return self


class Version(_Model):
    """One way of evaluating the policy: how it would be assigned, the files, the size, the designs chosen."""

    id: str = Field(pattern=r"^V[1-9]$")
    name: Text = {}
    assignment: Assignment = Assignment()
    files: list[Expected] = []
    sizes: list[Size] = []
    chosen: dict[str, str] = {}  # question -> design

    @model_validator(mode="after")
    def _consistent(self) -> Version:
        for ids, what in (([f.id for f in self.files], "files"),
                          ([s.indicator for s in self.sizes], "sizes")):
            if len(ids) != len(set(ids)):
                raise ValueError(f"version {self.id}: two {what} have the same name")
        return self


class Milestone(_Model):
    when: str = Field(max_length=100)
    text: Text


class Planning(_Model):
    """Section `planning` of the draft of a study."""

    versions: list[Version] = Field(default=[], max_length=MAX_VERSIONS)
    retained: str = ""
    calendar: list[Milestone] = []
    protection: Text = {}  # how the data are protected, in the evaluator's words
    ethics: Text = {}  # consent, information, approval

    @model_validator(mode="after")
    def _consistent(self) -> Planning:
        ids = [v.id for v in self.versions]
        if len(ids) != len(set(ids)):
            raise ValueError("two versions have the same number")
        if self.retained and self.retained not in ids:
            raise ValueError("the version retained does not exist")
        return self

    def version(self, name: str = "") -> Version:
        wanted = name or self.retained or (self.versions[0].id if self.versions else "")
        for version in self.versions:
            if version.id == wanted:
                return version
        raise PlanningError("no version of the evaluation is described yet")


class Planned(_Model):
    """A draft of a study, seen by the planning."""

    title: Text
    policy: PolicySpec
    evaluation: EvaluationSpec
    economics: EconomicsSpec
    planning: Planning

    def of(self, version: Version) -> PolicySpec:
        """The policy as this version would assign it."""
        return self.policy.model_copy(update={"assignment": version.assignment})


def planned(content: dict[str, Any], title: str) -> Planned:
    """Read what is typed. Errors name the fields, never what was typed."""
    try:
        found = Planned.model_validate({"title": {"en": title}, "policy": content.get("policy") or {},
                                        "evaluation": content.get("evaluation") or {},
                                        "economics": content.get("economics") or {},
                                        "planning": content.get("planning") or {}})
    except ValidationError as exc:
        said = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg'].removeprefix('Value error, ')}"
                for e in exc.errors()]
        raise PlanningError("; ".join(dict.fromkeys(said[:6]))) from exc
    for version in found.planning.versions:
        files = {f.id: f for f in version.files}
        for size in version.sizes:
            indicator = next((i for i in found.evaluation.indicators if i.id == size.indicator), None)
            if indicator is None:
                raise PlanningError(f"version {version.id}: no indicator is named {size.indicator}")
            if indicator.dataset not in files:
                raise PlanningError(f"version {version.id}: {size.indicator} is in no expected file")
    return found


def later(start: date | None, today: date) -> bool | None:
    """Whether the policy has yet to start. None when its start is not declared."""
    return None if start is None else start > today


def words(text: Text, lang: str) -> str:
    return re.sub(r"\s+", " ", text.get(lang) or text.get("en") or "").strip()
