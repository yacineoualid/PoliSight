"""The effect that a cost analysis uses: an accepted impact finding, or a labelled assumption."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, model_validator

from polisight.core.economics import Uncertain
from polisight.core.evaluation import Indicator
from polisight.methods.context import MethodError, NotReadyError
from polisight.validation.review import ReviewError, reviewed_findings

Array = NDArray[np.float64]
Z = 1.959964


class EffectSource(BaseModel):
    """`method`: the impact design whose accepted finding gives the effect. `assumed`: an entered
    figure, per unit reached, in the unit of the indicator; the result is then a scenario."""

    model_config = ConfigDict(extra="forbid")
    method: str | None = None
    assumed: Uncertain | None = None
    origin: str = ""

    @model_validator(mode="after")
    def _one(self) -> EffectSource:
        if (self.method is None) == (self.assumed is None):
            raise ValueError("an effect comes from the finding of a `method`, or is `assumed`")
        if self.assumed is not None and not self.origin.strip():
            raise ValueError("an assumed effect says where it comes from (`origin`)")
        return self


@dataclass(frozen=True)
class UnitEffect:
    """Effect on one unit reached, in units of the outcome (a share for a 0/1 outcome)."""

    value: float
    low: float
    high: float
    unit: str
    assumed: Uncertain | None
    finding: dict[str, Any] | None

    @property
    def detected(self) -> bool:
        if self.finding is not None:
            return bool(self.finding["impact"]["detected"])
        return not self.low <= 0 <= self.high

    def draw(self, rng: np.random.Generator, size: int) -> Array:
        """Draws whose middle is the estimate and whose 95 % range is the interval of the finding. The
        two sides may differ: intervals of a bootstrap or of a placebo test are not symmetric."""
        if self.assumed is not None:
            return self.assumed.draw(rng, size)
        z = rng.normal(size=size)
        return np.asarray(self.value + z * np.where(z < 0, self.value - self.low, self.high - self.value) / Z)


def is_share(indicator: Indicator, unit: str) -> bool:
    """A 0/1 outcome is estimated in percentage points: one unit in a hundred. A rate stays a rate."""
    return unit == "percentage points" and indicator.unit != "%"


def unit_effect(run_dir: Path, source: EffectSource, indicator: Indicator) -> UnitEffect:
    if source.assumed is not None:
        a = source.assumed
        if a.kind == "normal":
            low, high = a.central - Z * float(a.sd or 0), a.central + Z * float(a.sd or 0)
        else:
            low = a.central if a.low is None else a.low
            high = a.central if a.high is None else a.high
        return UnitEffect(a.central, low, high, indicator.unit, a, None)
    try:
        findings = reviewed_findings(run_dir)["findings"]
    except ReviewError as exc:
        raise NotReadyError(
            f"the effect of {source.method} is not released yet: write the report, then have "
            f"the effect reviewed"
        ) from exc
    mine = [
        f
        for f in findings
        if f["kind"] == "impact_estimate"
        and (f.get("method") or {}).get("id") == source.method
        and f["impact"]["estimand"]["outcome"] == indicator.id
    ]
    if not mine:
        raise NotReadyError(f"no effect of {source.method} on {indicator.id} in this run")
    accepted = [f for f in mine if f["status"] == "validated"]
    if not accepted:
        states = ", ".join(f"{f['id']} is {f['status']}" for f in mine)
        waiting = any(f["status"] == "candidate" for f in mine)
        raise NotReadyError(
            f"a cost analysis uses only an effect that a reviewer has accepted: {states}"
            + ("; it awaits a decision" if waiting else "; it cannot be used")
        )
    finding = accepted[0]
    values = {s["id"]: s["value"] for s in finding["statistics"]}
    impact = finding["impact"]
    bounds = [values[ref] for ref in impact["uncertainty"]["interval"]]
    estimate = values[impact["estimate"]]
    if estimate is None or None in bounds:
        raise MethodError(
            f"{finding['id']}: the interval is open or withheld, so the cost cannot be related to the effect"
        )
    unit = impact["estimand"]["unit_of_effect"]
    scale = 0.01 if is_share(indicator, unit) else 1.0
    return UnitEffect(
        estimate * scale, bounds[0] * scale, bounds[1] * scale, "" if scale != 1 else unit, None, finding
    )
