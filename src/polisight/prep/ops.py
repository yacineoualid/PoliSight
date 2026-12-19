"""Closed vocabulary of cleaning and derivation operations.

A study pack lists operations by name with their parameters. Each operation is
generic, validates its parameters, writes one journal entry with counts, and
records audit checkpoints. No operation logs a value taken from a row.

Thesis references: §5.3.2 (steps 2 to 5), §5.4 (derived variables).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
import yaml
from pydantic import BaseModel, ConfigDict

from polisight.core.journal import Journal
from polisight.core.pack import Pack

Mode = Literal["product", "replication"]


@dataclass
class Context:
    pack: Pack
    journal: Journal
    mode: Mode
    source: str = ""

    def log(self, step: str, operation: str, message: str, **counts: int | float) -> None:
        self.journal.log(step, self.source, operation, message, counts=counts)

    def audit(self, name: str, value: int | float) -> None:
        self.journal.audit(f"{self.source}.{name}", value)


class _Params(BaseModel):
    model_config = ConfigDict(extra="forbid")


OpFunction = Callable[[pd.DataFrame, Any, Context], pd.DataFrame]
_REGISTRY: dict[str, tuple[type[_Params], OpFunction]] = {}


def operation(name: str, params: type[_Params]) -> Callable[[OpFunction], OpFunction]:
    def register(function: OpFunction) -> OpFunction:
        _REGISTRY[name] = (params, function)
        return function

    return register


def operation_names() -> list[str]:
    return sorted(_REGISTRY)


def apply_operations(
    df: pd.DataFrame, steps: list[dict[str, Any]], ctx: Context
) -> pd.DataFrame:
    """Apply a list of pack-declared operations in order."""
    for step in steps:
        spec = dict(step)
        name = spec.pop("op", None)
        if name not in _REGISTRY:
            raise ValueError(f"unknown operation `{name}`; known: {operation_names()}")
        model, function = _REGISTRY[name]
        before = len(ctx.journal.entries)
        df = function(df, model.model_validate(spec), ctx)
        if len(ctx.journal.entries) == before:
            raise RuntimeError(f"operation `{name}` wrote no journal entry")
    return df


def validate_operations(steps: list[dict[str, Any]]) -> None:
    """Check names and parameters without running anything."""
    for step in steps:
        spec = dict(step)
        name = spec.pop("op", None)
        if name not in _REGISTRY:
            raise ValueError(f"unknown operation `{name}`; known: {operation_names()}")
        _REGISTRY[name][0].model_validate(spec)


def _strip_accents(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def read_table(path: Path) -> tuple[str, dict[str, Any]]:
    """Read a versioned mapping table or reference list of a pack: `version` and `map`."""
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    if not isinstance(raw, dict) or "version" not in raw or not isinstance(raw.get("map"), dict):
        raise ValueError(f"{path.name}: a table needs a `version` and a `map`")
    return str(raw["version"]), {str(k): v for k, v in raw["map"].items()}


def _stripped(series: pd.Series) -> pd.Series:
    """Values as stripped strings; missing stays missing."""
    return series.map(lambda v: v if pd.isna(v) else str(v).strip())


# ----------------------------------------------------------------- typing ---


class ToNumber(_Params):
    column: str
    to: str | None = None
    checkpoint: bool = False


@operation("to_number", ToNumber)
def to_number(df: pd.DataFrame, p: ToNumber, ctx: Context) -> pd.DataFrame:
    target = p.to or p.column
    filled = int(df[p.column].notna().sum())
    df[target] = pd.to_numeric(df[p.column], errors="coerce")
    lost = filled - int(df[target].notna().sum())
    if p.checkpoint:
        ctx.audit(f"{p.column}.non_numeric", lost)
    ctx.log("clean", "to_number", f"{p.column}: typed as number", non_numeric=lost)
    return df


class ToDate(_Params):
    column: str
    to: str | None = None


@operation("to_date", ToDate)
def to_date(df: pd.DataFrame, p: ToDate, ctx: Context) -> pd.DataFrame:
    target = p.to or p.column
    filled = int(df[p.column].notna().sum())
    df[target] = pd.to_datetime(df[p.column], errors="coerce")
    lost = filled - int(df[target].notna().sum())
    ctx.log("clean", "to_date", f"{p.column}: typed as date", unparsable=lost)
    return df


class Strip(_Params):
    column: str
    to: str


@operation("strip", Strip)
def strip(df: pd.DataFrame, p: Strip, ctx: Context) -> pd.DataFrame:
    df[p.to] = _stripped(df[p.column])
    ctx.log("clean", "strip", f"{p.column}: surrounding spaces removed")
    return df


# ------------------------------------------------------------ codings (é2) ---


class NormaliseLabel(_Params):
    column: str
    to: str
    strip_leading_digits: bool = False
    aliases: dict[str, str] = {}
    count_pattern: str | None = None


@operation("normalise_label", NormaliseLabel)
def normalise_label(df: pd.DataFrame, p: NormaliseLabel, ctx: Context) -> pd.DataFrame:
    """Upper-case, unaccented label taken from a value that may carry a numeric code."""

    def clean(value: Any) -> Any:
        if pd.isna(value):
            return np.nan
        text = str(value).strip()
        if p.strip_leading_digits:
            text = re.sub(r"^\d+\s*", "", text)
        text = text.replace("\t", " ").strip().upper()
        text = re.sub(r"\s+", " ", _strip_accents(text))
        return p.aliases.get(text, text) if text else np.nan

    counts: dict[str, int] = {}
    if p.count_pattern is not None:
        counts["pattern_count"] = int(
            df[p.column].map(lambda v: False if pd.isna(v) else p.count_pattern in str(v)).sum()
        )
        ctx.audit(f"{p.column}.pattern_count", counts["pattern_count"])
    df[p.to] = df[p.column].map(clean)
    ctx.log("clean", "normalise_label", f"{p.column}: label normalised", **counts)
    return df


class RecodeRule(_Params):
    value: str
    any_contains: list[str] = []
    all_contain: list[str] = []
    startswith: str | None = None


class RecodeRules(_Params):
    column: str
    to: str
    rules: list[RecodeRule]


@operation("recode_rules", RecodeRules)
def recode_rules(df: pd.DataFrame, p: RecodeRules, ctx: Context) -> pd.DataFrame:
    """Recode free spellings into a closed set. The first rule that matches wins."""

    def recode(value: Any) -> Any:
        if pd.isna(value):
            return np.nan
        text = str(value).strip().lower()
        for rule in p.rules:
            if (
                any(token in text for token in rule.any_contains)
                or (rule.all_contain and all(token in text for token in rule.all_contain))
                or (rule.startswith is not None and text.startswith(rule.startswith))
            ):
                return rule.value
        return np.nan

    df[p.to] = df[p.column].map(recode)
    unrecognised = int((df[p.column].notna() & df[p.to].isna()).sum())
    ctx.log("clean", "recode_rules", f"{p.column}: recoded", unrecognised=unrecognised)
    return df


# ------------------------------------------------- reference tables (é3) ---


class MapValues(_Params):
    column: str
    to: str
    table: str
    default: str | None = None


@operation("map_values", MapValues)
def map_values(df: pd.DataFrame, p: MapValues, ctx: Context) -> pd.DataFrame:
    """Harmonise through a mapping table of the pack. Unmapped values are counted."""
    version, table = read_table(ctx.pack.resolve(p.table))
    values = df[p.column]
    mapped = values.map(table)
    unmapped = int((values.notna() & mapped.isna()).sum())
    if p.default is not None:
        mapped = mapped.where(~(values.notna() & mapped.isna()), p.default)
    df[p.to] = mapped
    ctx.log(
        "map",
        "map_values",
        f"{p.column} -> {p.to} through {p.table} (version {version})",
        categories=len(table),
        unmapped=unmapped,
        unmapped_set_to_default=unmapped if p.default is not None else 0,
    )
    return df


class ClosedList(_Params):
    column: str
    to: str
    list: str
    flag: str
    checkpoint: bool = True


@operation("closed_list", ClosedList)
def closed_list(df: pd.DataFrame, p: ClosedList, ctx: Context) -> pd.DataFrame:
    """Closed reference list with an ordinal code.

    A value outside the list becomes missing and its row is flagged: such a value
    is the trace of a shifted row, which needs manual realignment (§5.3.2, step 4).
    """
    version, raw_codes = read_table(ctx.pack.resolve(p.list))
    codes = {k: float(v) for k, v in raw_codes.items()}
    values = _stripped(df[p.column])
    df[p.to] = values.map(codes)
    outside = values.notna() & ~values.isin(list(codes))
    if p.flag in df.columns:
        df[p.flag] = df[p.flag].astype(bool) | outside
    else:
        df[p.flag] = outside
    if p.checkpoint:
        ctx.audit(f"{p.column}.out_of_list", int(outside.sum()))
    ctx.log(
        "check",
        "closed_list",
        f"{p.column}: checked against {p.list} (version {version}); "
        "values outside set to missing, rows flagged",
        out_of_list=int(outside.sum()),
    )
    return df


# ------------------------------------------------- consistency checks (é4) ---


class YearDifference(_Params):
    year: str
    date: str
    to: str


@operation("year_difference", YearDifference)
def year_difference(df: pd.DataFrame, p: YearDifference, ctx: Context) -> pd.DataFrame:
    df[p.to] = df[p.year] - df[p.date].dt.year
    ctx.log("feature", "year_difference", f"{p.to} = {p.year} - year({p.date})")
    return df


class Bounds(_Params):
    column: str
    min: float
    max: float
    flag: str | None = None


@operation("bounds", Bounds)
def bounds(df: pd.DataFrame, p: Bounds, ctx: Context) -> pd.DataFrame:
    """Validity bounds. A value outside becomes missing; it is never clipped."""
    outside = (df[p.column] < p.min) | (df[p.column] > p.max)
    if p.flag:
        df[p.flag] = outside
    df.loc[outside, p.column] = np.nan
    ctx.audit(f"{p.column}.out_of_bounds", int(outside.sum()))
    ctx.log(
        "check",
        "bounds",
        f"{p.column}: values outside [{p.min:g}; {p.max:g}] set to missing",
        out_of_bounds=int(outside.sum()),
    )
    return df


class FlagDuplicates(_Params):
    key: str
    flag: str


@operation("flag_duplicates", FlagDuplicates)
def flag_duplicates(df: pd.DataFrame, p: FlagDuplicates, ctx: Context) -> pd.DataFrame:
    """Duplicates on a key are flagged, never removed. Missing keys are not duplicates."""
    keys = df[p.key].map(lambda v: v if pd.isna(v) else str(v))
    df[p.flag] = keys.duplicated(keep="first") & keys.notna()
    ctx.audit(f"{p.key}.duplicates", int(df[p.flag].sum()))
    ctx.log("check", "flag_duplicates", f"{p.key}: duplicates flagged", duplicates=int(df[p.flag].sum()))
    return df


class CountWhere(_Params):
    column: str
    comparison: Literal["gt", "eq"]
    value: float
    checkpoint: str


@operation("count_where", CountWhere)
def count_where(df: pd.DataFrame, p: CountWhere, ctx: Context) -> pd.DataFrame:
    hits = df[p.column] > p.value if p.comparison == "gt" else df[p.column] == p.value
    ctx.audit(p.checkpoint, int(hits.sum()))
    ctx.log("audit", "count_where", f"{p.column} {p.comparison} {p.value:g}", count=int(hits.sum()))
    return df


class FilterRows(_Params):
    column: str
    equals: str


@operation("filter_rows", FilterRows)
def filter_rows(df: pd.DataFrame, p: FilterRows, ctx: Context) -> pd.DataFrame:
    before = len(df)
    df = df[df[p.column] == p.equals].reset_index(drop=True)
    ctx.log("clean", "filter_rows", f"rows kept where {p.column} has the declared value",
            rows_before=before, rows_after=len(df))
    return df


class Deduplicate(_Params):
    key: str
    order_by: str
    keep: Literal["last"] = "last"


@operation("deduplicate", Deduplicate)
def deduplicate(df: pd.DataFrame, p: Deduplicate, ctx: Context) -> pd.DataFrame:
    """One row per key: the last one in the order of `order_by`, missing values first.

    Product mode sorts with a stable algorithm, so ties keep the order of the file.
    Replication mode makes the call of the original script, whose default sort is
    not stable (SPEC quirk P15).
    """
    before = len(df)
    kind: Literal["quicksort", "stable"] = "quicksort" if ctx.mode == "replication" else "stable"
    df = (
        df.sort_values(p.order_by, na_position="first", kind=kind)
        .drop_duplicates(p.key, keep=p.keep)
        .reset_index(drop=True)
    )
    ctx.audit("deduplicated", before - len(df))
    ctx.log("check", "deduplicate", f"one row per {p.key}, last {p.order_by} kept",
            rows_before=before, rows_after=len(df))
    return df


class AggregateCount(_Params):
    key: str
    to: str


@operation("aggregate_count", AggregateCount)
def aggregate_count(df: pd.DataFrame, p: AggregateCount, ctx: Context) -> pd.DataFrame:
    """Replace the table by one row per key with the number of its rows."""
    before = len(df)
    ctx.audit("unique_keys", int(df[p.key].nunique()))
    out = df.groupby(p.key).size().rename(p.to).reset_index()
    ctx.log("clean", "aggregate_count", f"rows counted by {p.key}",
            rows_before=before, rows_after=len(out))
    return out


# ------------------------------------------------------------ linkage keys ---


class NormaliseName(_Params):
    column: str
    to: str
    profile: str


def normalise_name(value: Any, remove_tokens: list[str]) -> Any:
    """Linkage key from a name: case, accents, declared tokens, non-alphanumerics (§5.2.3)."""
    if pd.isna(value):
        return np.nan
    text = _strip_accents(str(value).upper().strip())
    if remove_tokens:
        text = re.sub(r"\b(" + "|".join(map(re.escape, remove_tokens)) + r")\b", "", text)
    text = re.sub(r"[^A-Z0-9]", "", text)
    return text if text else np.nan


@operation("normalise_name", NormaliseName)
def normalise_name_op(df: pd.DataFrame, p: NormaliseName, ctx: Context) -> pd.DataFrame:
    tokens = ctx.pack.name_profiles[p.profile].remove_tokens
    df[p.to] = df[p.column].map(lambda v: normalise_name(v, tokens))
    empty = int((df[p.column].notna() & df[p.to].isna()).sum())
    ctx.log("link", "normalise_name", f"{p.column}: normalised key ({p.profile})",
            names_without_key=empty)
    return df


class CanonicalKey(_Params):
    column: str
    to: str


@operation("canonical_key", CanonicalKey)
def canonical_key(df: pd.DataFrame, p: CanonicalKey, ctx: Context) -> pd.DataFrame:
    """Exact key as text. Missing stays missing, so that it can never match.

    Product mode writes whole numbers without a decimal part, so that 12 and 12.0
    are the same key. Replication mode keeps the text form of each value as the
    original script does (SPEC quirk P13).
    """

    def key(value: Any) -> Any:
        if pd.isna(value):
            return np.nan
        if ctx.mode == "product" and isinstance(value, float | np.floating) and value.is_integer():
            return str(int(value))
        text = str(value).strip()
        return text if text else np.nan

    df[p.to] = df[p.column].map(key)
    ctx.log("link", "canonical_key", f"{p.column}: exact key")
    return df


# ------------------------------------------------- derived variables (§5.4) ---


class Ratio(_Params):
    numerator: str
    denominator: str
    to: str
    require: Literal["none", "both_positive"] = "none"


@operation("ratio", Ratio)
def ratio(df: pd.DataFrame, p: Ratio, ctx: Context) -> pd.DataFrame:
    if p.require == "both_positive":
        ok = (df[p.numerator] > 0) & (df[p.denominator] > 0)
        df[p.to] = np.where(ok, df[p.numerator] / df[p.denominator], np.nan)
    else:
        df[p.to] = df[p.numerator] / df[p.denominator]
    ctx.log("feature", "ratio", f"{p.to} = {p.numerator} / {p.denominator}",
            computable=int(df[p.to].notna().sum()))
    return df


class RelativeChange(_Params):
    new: str
    old: str
    to: str
    checkpoint: bool = False


@operation("relative_change", RelativeChange)
def relative_change(df: pd.DataFrame, p: RelativeChange, ctx: Context) -> pd.DataFrame:
    """Relative change on strictly positive pairs only.

    A zero may mean no activity or no declaration. It is never imputed and never
    enters a ratio (§5.3.2, step 5).
    """
    both = (df[p.new] > 0) & (df[p.old] > 0)
    df[p.to] = np.where(both, (df[p.new] - df[p.old]) / df[p.old], np.nan)
    if p.checkpoint:
        ctx.audit(f"{p.to}.computable", int(both.sum()))
    ctx.log("feature", "relative_change", f"{p.to}: computed on strictly positive pairs",
            computable=int(both.sum()), excluded=int(len(df) - both.sum()))
    return df


class IsPositive(_Params):
    column: str
    to: str


@operation("is_positive", IsPositive)
def is_positive(df: pd.DataFrame, p: IsPositive, ctx: Context) -> pd.DataFrame:
    df[p.to] = (df[p.column] > 0).astype(int)
    ctx.log("feature", "is_positive", f"{p.to} = {p.column} > 0", positive=int(df[p.to].sum()))
    return df


class Copy(_Params):
    column: str
    to: str


@operation("copy", Copy)
def copy(df: pd.DataFrame, p: Copy, ctx: Context) -> pd.DataFrame:
    df[p.to] = df[p.column]
    ctx.log("feature", "copy", f"{p.to} = {p.column}")
    return df


class Equals(_Params):
    column: str
    value: int | float | str
    to: str


@operation("equals", Equals)
def equals(df: pd.DataFrame, p: Equals, ctx: Context) -> pd.DataFrame:
    df[p.to] = (df[p.column] == p.value).astype(int)
    ctx.log("feature", "equals", f"{p.to}: indicator on {p.column}", count=int(df[p.to].sum()))
    return df


class Completeness(_Params):
    group: str
    to: str


@operation("completeness", Completeness)
def completeness(df: pd.DataFrame, p: Completeness, ctx: Context) -> pd.DataFrame:
    """Share of filled cells among the columns of a presence group."""
    columns = [c for c in df.columns if c.startswith(f"{p.group}__")]
    if columns:
        df[p.to] = df[columns].astype(float).mean(axis=1)
    ctx.log("feature", "completeness", f"{p.to}: share of filled fields", fields=len(columns))
    return df
