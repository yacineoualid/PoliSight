"""Eligibility rules and amounts as data, never as code (docs/SPEC_PHASE2.md, section 10.1).

A rule is a tree: `all`, `any` or `not` over terms that compare one recorded variable with a
declared value. A small interpreter reads it; no expression is evaluated. A variable that is
missing for a unit leaves the term undecided for that unit, and the rule too when the answer
depends on it: a unit is never counted as entitled, or as not entitled, for lack of data.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator

Array = NDArray[np.float64]
Mask = NDArray[np.bool_]
Operator = Literal["==", "!=", "<", "<=", ">", ">=", "in", "between", "is_missing"]
ORDERED = ("<", "<=", ">", ">=", "between")


class RuleError(ValueError):
    """A rule cannot be applied to the data. Messages hold names of variables, never values."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


class Rule(_Model):
    all: list[Rule] | None = None
    any: list[Rule] | None = None
    not_: Rule | None = Field(default=None, alias="not")
    var: str | None = None
    op: Operator | None = None
    value: Any = None

    @model_validator(mode="after")
    def _one_form(self) -> Rule:
        forms = [self.all is not None, self.any is not None, self.not_ is not None, self.var is not None]
        if sum(forms) != 1:
            raise ValueError("a rule is one of `all`, `any`, `not`, or a term with `var` and `op`")
        if self.all == [] or self.any == []:
            raise ValueError("`all` and `any` hold at least one rule")
        if self.var is None:
            if self.op is not None or self.value is not None:
                raise ValueError("`op` and `value` belong to a term with `var`")
            return self
        if self.op is None:
            raise ValueError(f"the term on `{self.var}` has no operator")
        if (self.value is None) != (self.op == "is_missing"):
            raise ValueError(f"`{self.op}` on `{self.var}`: every operator but `is_missing` takes a value")
        if self.op == "in" and not (isinstance(self.value, list) and self.value):
            raise ValueError(f"`in` on `{self.var}` takes a list")
        if self.op == "between":
            ends = self.value
            if not (isinstance(ends, list) and len(ends) == 2 and all_numbers(ends) and ends[0] <= ends[1]):
                raise ValueError(f"`between` on `{self.var}` takes two numbers in order")
        elif self.op in ORDERED and not _is_number(self.value):
            raise ValueError(f"`{self.op}` on `{self.var}` takes a number")
        elif self.op in ("==", "!=") and isinstance(self.value, list | dict):
            raise ValueError(f"`{self.op}` on `{self.var}` takes one value")
        return self

    def variables(self) -> list[str]:
        """Every variable the rule reads, in order of appearance."""
        if self.var is not None:
            return [self.var]
        parts = self.all or self.any or ([self.not_] if self.not_ else [])
        return list(dict.fromkeys(name for part in parts for name in part.variables()))


def all_numbers(values: list[Any]) -> bool:
    return all(map(_is_number, values))


class Step(_Model):
    up_to: float | None = None  # included; none: no upper limit
    value: float


class Amount(_Model):
    """What an entitled unit receives in a year."""

    kind: Literal["fixed", "rate", "bracket"]
    value: float | None = None  # fixed
    of: str | None = None  # rate and bracket: the variable it depends on
    share: float | None = None  # rate
    cap: float | None = None
    steps: list[Step] = []  # bracket, from the lowest; nothing is paid above the last limit

    @model_validator(mode="after")
    def _complete(self) -> Amount:
        given = {k for k in ("value", "of", "share", "cap") if getattr(self, k) is not None}
        given |= {"steps"} if self.steps else set()
        needed = {"fixed": {"value"}, "rate": {"of", "share"}, "bracket": {"of", "steps"}}[self.kind]
        allowed = needed | ({"cap"} if self.kind == "rate" else set())
        if not needed <= given <= allowed:
            raise ValueError(f"an amount of kind `{self.kind}` takes {sorted(allowed)}")
        limits = [step.up_to for step in self.steps]
        if any(limit is None for limit in limits[:-1]):
            raise ValueError("only the last step has no upper limit")
        known = [limit for limit in limits if limit is not None]
        if known != sorted(set(known)):
            raise ValueError("steps go from the lowest limit to the highest")
        amounts = [self.value, self.share, self.cap, *(step.value for step in self.steps)]
        if any(v is not None and v < 0 for v in amounts):
            raise ValueError("an amount is not negative")
        return self


class Eligibility(_Model):
    text: dict[str, str] = {}
    rule: Rule | None = None
    amount: Amount | None = None

    def variables(self) -> list[str]:
        names = self.rule.variables() if self.rule else []
        return list(dict.fromkeys([*names, *([self.amount.of] if self.amount and self.amount.of else [])]))


@dataclass(frozen=True)
class Decision:
    yes: Mask
    unknown: Mask

    @property
    def no(self) -> Mask:
        return np.asarray(~self.yes & ~self.unknown)


def _column(table: pd.DataFrame, name: str) -> pd.Series:
    if name not in table.columns:
        raise RuleError(f"the rule uses `{name}`, which the data do not record")
    return table[name]


def _numbers(table: pd.DataFrame, name: str) -> Array:
    column = _column(table, name)
    values = pd.to_numeric(column, errors="coerce")
    if (values.isna() & column.notna()).any():
        raise RuleError(f"the rule compares `{name}` with a number, and it does not hold numbers")
    return values.to_numpy(dtype=float)


def _term(rule: Rule, table: pd.DataFrame) -> Decision:
    name, op, value = str(rule.var), rule.op, rule.value
    missing = _column(table, name).isna().to_numpy()
    if op == "is_missing":
        return Decision(missing, np.zeros(len(table), dtype=bool))
    if op in ORDERED:
        x = _numbers(table, name)
        with np.errstate(invalid="ignore"):
            if op == "between":
                yes = (x >= value[0]) & (x <= value[1])
            else:
                yes = {"<": x < value, "<=": x <= value, ">": x > value, ">=": x >= value}[str(op)]
        return Decision(np.asarray(yes) & ~missing, missing)
    wanted = value if isinstance(value, list) else [value]
    if all_numbers(wanted) or all(isinstance(v, bool) for v in wanted):
        yes = np.isin(_numbers(table, name), [float(v) for v in wanted])
    else:
        yes = table[name].astype(str).isin([str(v) for v in wanted]).to_numpy()
    return Decision((~yes if op == "!=" else yes) & ~missing, missing)


def evaluate(rule: Rule, table: pd.DataFrame) -> Decision:
    """Which rows satisfy the rule, and for which rows the data cannot say."""
    if rule.var is not None:
        return _term(rule, table)
    if rule.not_ is not None:
        inner = evaluate(rule.not_, table)
        return Decision(inner.no, inner.unknown)
    parts = [evaluate(part, table) for part in (rule.all or rule.any or [])]
    if rule.all is not None:  # one refusal is enough to decide, whatever is missing elsewhere
        yes = np.logical_and.reduce([p.yes for p in parts])
        no = np.logical_or.reduce([p.no for p in parts])
    else:
        yes = np.logical_or.reduce([p.yes for p in parts])
        no = np.logical_and.reduce([p.no for p in parts])
    return Decision(np.asarray(yes), np.asarray(~yes & ~no))


def amounts(amount: Amount, table: pd.DataFrame) -> Array:
    """What each row would receive if entitled; missing when the variable it depends on is."""
    if amount.kind == "fixed":
        return np.full(len(table), float(amount.value or 0))
    x = _numbers(table, str(amount.of))
    if amount.kind == "rate":
        paid = x * float(amount.share or 0)
        return np.asarray(paid if amount.cap is None else np.minimum(paid, amount.cap))
    out = np.where(np.isnan(x), np.nan, 0.0)
    for step in reversed(amount.steps):
        out = np.where(x <= (np.inf if step.up_to is None else step.up_to), step.value, out)
    return np.asarray(out)


SIGNS = {"==": "=", "!=": "≠", "<=": "≤", ">=": "≥", "<": "<", ">": ">"}


def describe(rule: Rule, lang: str = "en") -> str:
    """The rule in words and signs, for a statement or a table."""
    french = lang == "fr"

    def show(value: Any) -> str:
        return f"{value:g}" if _is_number(value) and abs(value) < 1e6 else str(value)

    def inner(part: Rule) -> str:
        text = describe(part, lang)
        return f"({text})" if part.all or part.any else text

    if rule.not_ is not None:
        return ("non " if french else "not ") + f"({describe(rule.not_, lang)})"
    if rule.var is None:
        joint = (" et " if french else " and ") if rule.all else (" ou " if french else " or ")
        parts = rule.all or rule.any or []
        return describe(parts[0], lang) if len(parts) == 1 else joint.join(map(inner, parts))
    if rule.op == "is_missing":
        return f"{rule.var} " + ("manquant" if french else "missing")
    if rule.op == "between":
        low, high = map(show, rule.value)
        return f"{rule.var} " + (f"entre {low} et {high}" if french else f"between {low} and {high}")
    if rule.op == "in":
        return f"{rule.var} " + ("parmi " if french else "in ") + ", ".join(map(show, rule.value))
    return f"{rule.var} {SIGNS[str(rule.op)]} {show(rule.value)}"
