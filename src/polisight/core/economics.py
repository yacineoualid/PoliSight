"""What a cost analysis needs and the engine never supplies: discount rate, deflator, value of an
outcome, thresholds. Each is declared in the pack with its source (docs/SPEC_PHASE2.md, 10.3 to 10.5).
"""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, model_validator

Array = NDArray[np.float64]
Text = dict[str, str]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(_Model):
    text: str
    document: str | None = None


class Uncertain(_Model):
    """A figure and how sure one is of it."""

    kind: Literal["fixed", "uniform", "triangular", "normal"] = "fixed"
    value: float | None = None  # the figure itself; for a uniform range, its middle when not given
    low: float | None = None
    high: float | None = None
    sd: float | None = None

    @model_validator(mode="after")
    def _complete(self) -> Uncertain:
        given = {k for k in ("value", "low", "high", "sd") if getattr(self, k) is not None}
        needed = {"fixed": {"value"}, "uniform": {"low", "high"}, "triangular": {"value", "low", "high"},
                  "normal": {"value", "sd"}}[self.kind]
        if not needed <= given <= needed | ({"value"} if self.kind == "uniform" else set()):
            raise ValueError(f"a `{self.kind}` figure takes {sorted(needed)}")
        if self.low is not None and self.high is not None:
            if not self.low <= self.central <= self.high or self.low == self.high:
                raise ValueError("the range does not hold the figure, or is empty")
        if self.sd is not None and self.sd <= 0:
            raise ValueError("a standard deviation is positive")
        return self

    @property
    def central(self) -> float:
        if self.value is not None:
            return self.value
        return (float(self.low or 0) + float(self.high or 0)) / 2

    def draw(self, rng: np.random.Generator, size: int) -> Array:
        if self.kind == "uniform":
            return rng.uniform(float(self.low or 0), float(self.high or 0), size)
        if self.kind == "triangular":
            return rng.triangular(float(self.low or 0), self.central, float(self.high or 0), size)
        if self.kind == "normal":
            return rng.normal(self.central, float(self.sd or 0), size)
        return np.full(size, self.central)


class Declared(_Model):
    """One figure with its source."""

    value: float
    source: Source


class UncertainDeclared(_Model):
    amount: Uncertain
    source: Source


class Deflator(_Model):
    """Price index by year, a public aggregate. Only its ratios matter."""

    by_year: dict[int, float]
    publication: Source

    @model_validator(mode="after")
    def _positive(self) -> Deflator:
        if not self.by_year or min(self.by_year.values()) <= 0:
            raise ValueError("a price index holds positive figures")
        return self


class ValuedOutcome(_Model):
    outcome: str  # an indicator
    unit: Text  # one unit of it in words: "additional student enrolled in a second year"
    value: UncertainDeclared | None = None  # money for one unit: needed by a cost-benefit analysis
    threshold: Declared | None = None  # the most one would pay for one unit


class EconomicsSpec(_Model):
    discount_rate: Declared | None = None
    base_year: int | None = None  # year to which amounts are discounted; the first year when not given
    deflator: Deflator | None = None
    outcomes: list[ValuedOutcome] = []
    not_valued: list[Text] = []  # benefits and harms that no figure covers: listed with the result

    @model_validator(mode="after")
    def _once(self) -> EconomicsSpec:
        names = [o.outcome for o in self.outcomes]
        if len(names) != len(set(names)):
            raise ValueError("an outcome is valued once")
        if self.discount_rate is not None and not 0 <= self.discount_rate.value < 1:
            raise ValueError("a discount rate is a share: 0.03 for 3 %")
        return self

    def of(self, outcome: str) -> ValuedOutcome | None:
        return next((o for o in self.outcomes if o.outcome == outcome), None)


def texts(source: dict[str, Any] | Source) -> str:
    return source.text if isinstance(source, Source) else str(source.get("text", ""))
