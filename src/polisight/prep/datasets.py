"""Preparation of declared datasets other than the unit registry.

docs/SPEC_PHASE2.md, sections 3.3 and 3.6. A dataset is read through the same
whitelist and operations as any source, checked against its declared shape, and
written with a summary of counts. This module prepares aggregate shapes (place
panels and time series); unit-level shapes other than the registry (panels,
surveys) get pseudonymised identifiers and stay in the analysis store. Documents
go to the evidence library, and contributions to zone A without contact details.
Event logs are refused: no method reads them yet.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from polisight.core.datasets import AGGREGATE_SHAPES, CORPUS_SHAPES, DatasetSpec
from polisight.core.pack import Pack
from polisight.library.extract import DocumentError
from polisight.library.store import Library
from polisight.prep.ops import Context
from polisight.prep.privacy import Vault, study_identifiers
from polisight.qualitative.corpus import (
    TABLES,
    Contribution,
    QualitativeError,
    read_contributions,
    write_contributions,
)

DIRECTORY = "datasets"
UNIT_SHAPES = ("unit_panel", "survey")  # other than the registry, which the pipeline builds
_FREQ = {"year": "Y", "quarter": "Q", "month": "M", "week": "W", "day": "D"}


class DatasetError(ValueError):
    """A dataset does not have its declared shape. Messages hold counts and names, never values."""


def to_periods(values: pd.Series, frequency: str) -> pd.Series:
    """Parse a period column. Years are integers; other frequencies are ISO-like strings."""
    try:
        if frequency == "year":
            numbers = pd.to_numeric(values, errors="raise")
            if (numbers != numbers.round()).any():
                raise ValueError
            return pd.Series(pd.PeriodIndex(numbers.astype(int).astype(str), freq="Y"), index=values.index)
        return pd.Series(pd.PeriodIndex(values.astype(str), freq=_FREQ[frequency]), index=values.index)
    except (ValueError, TypeError) as exc:
        raise DatasetError(f"period values do not parse at frequency `{frequency}`") from exc


def period_of(day: Any, frequency: str) -> pd.Period:
    """The period of the declared frequency that holds a date."""
    return pd.Period(day.isoformat(), freq=_FREQ[frequency])


def _gaps(periods: pd.Series) -> int:
    """Periods missing between the first and the last one observed."""
    ordinals = periods.map(lambda p: p.ordinal)
    return int(ordinals.max() - ordinals.min() + 1 - ordinals.nunique())


def check_dataset(
    name: str, spec: DatasetSpec, table: pd.DataFrame, pack: Pack, ctx: Context
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Validate one aggregate dataset and apply its disclosure rule. Returns table and summary."""
    missing = [v for v in spec.variables() if v not in table.columns]
    if missing:
        raise DatasetError(
            f"dataset `{name}`: variables with a role that the source does not provide: {missing}"
        )
    table = table[spec.variables()].copy()
    period_var, place_var = spec.one("period"), spec.one("place_id") or spec.one("unit_id")
    assert period_var is not None and spec.period is not None
    keys = [k for k in (place_var, period_var) if k]
    empty = int(table[keys].isna().any(axis=1).sum())
    if empty:
        raise DatasetError(f"dataset `{name}`: {empty} rows without a place or a period")
    periods = to_periods(table[period_var], spec.period.frequency)
    duplicates = int(
        table.assign(_p=periods).duplicated(subset=[*([place_var] if place_var else []), "_p"]).sum()
    )
    if duplicates:
        raise DatasetError(f"dataset `{name}`: {duplicates} rows repeat a place and period")

    summary: dict[str, Any] = {
        "entity": "unit" if spec.one("unit_id") else "place",
        "shape": spec.shape,
        "disclosure": spec.disclosure,
        "rows_read": len(table),
        "frequency": spec.period.frequency,
        "roles": {k: v for k, v in sorted(spec.roles.items())},
    }
    dropped = 0
    if spec.disclosure == "derived_aggregate":
        count_var = spec.one("cell_count")
        assert count_var is not None
        counts = pd.to_numeric(table[count_var], errors="coerce")
        keep = counts >= pack.privacy.min_cell
        dropped = int((~keep).sum())
        table, periods = table[keep].copy(), periods[keep]
        ctx.log(
            "disclosure",
            "min_cell_rows",
            "rows of a derived aggregate that rest on fewer units than the minimum cell dropped",
            rows_dropped=dropped,
            rows_kept=len(table),
            min_cell=pack.privacy.min_cell,
        )
    small_places = 0
    floor = pack.privacy.min_place_population
    if floor is not None and place_var and spec.one("population"):
        size = pd.to_numeric(table[spec.one("population")], errors="coerce")
        smallest = size.groupby(table[place_var]).min()
        small = smallest.index[smallest < floor]
        small_places = len(small)
        keep = ~table[place_var].isin(small)
        table, periods = table[keep].copy(), periods[keep]
        ctx.log(
            "disclosure",
            "min_place_population",
            "places under the minimum population removed",
            places_removed=small_places,
            rows_kept=len(table),
        )
    if table.empty:
        raise DatasetError(f"dataset `{name}`: no row is left after the disclosure rules")

    if place_var:
        per_place = periods.groupby(table[place_var])
        gaps = int(per_place.apply(_gaps).sum())
        places = int(table[place_var].nunique())
        complete = int((per_place.nunique() == periods.nunique()).sum())
    else:
        gaps, places, complete = _gaps(periods), 0, 0
    reversals = 0
    treatment = spec.one("treatment")
    if treatment and place_var:
        ordered = table.assign(_o=periods.map(lambda p: p.ordinal)).sort_values([place_var, "_o"])
        binary = (pd.to_numeric(ordered[treatment], errors="coerce").fillna(0) > 0).astype(int)
        reversals = int(
            (binary.groupby(ordered[place_var]).diff() < 0).groupby(ordered[place_var]).any().sum()
        )
    treated_places = 0
    start = spec.one("treatment_start")
    if start and place_var:
        treated_places = int(table.groupby(place_var)[start].first().notna().sum())

    table[period_var] = periods.astype(str)
    order = [k for k in (place_var, period_var) if k]
    table = table.sort_values(order, kind="mergesort").reset_index(drop=True)
    summary.update(
        {
            "rows": len(table),
            "rows_dropped_under_min_cell": dropped,
            "places": places,
            "places_removed_under_min_population": small_places,
            "periods": int(periods.nunique()),
            "first_period": str(periods.min()),
            "last_period": str(periods.max()),
            "missing_periods": gaps,
            "places_with_every_period": complete,
            "treated_places": treated_places,
            "treatment_reversals": reversals,
        }
    )
    ctx.log(
        "dataset",
        "shape",
        f"dataset `{name}` checked against its declared shape",
        rows=len(table),
        places=places,
        periods=summary["periods"],
        missing_periods=gaps,
        treatment_reversals=reversals,
    )
    return table, summary


def check_survey(name: str, spec: DatasetSpec, table: pd.DataFrame, ctx: Context
                 ) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Validate a survey: one row per respondent, a positive weight, and its design. Respondents
    without a usable weight stand for nobody: they are dropped and counted."""
    missing = [v for v in spec.variables() if v not in table.columns]
    if missing:
        raise DatasetError(
            f"dataset `{name}`: variables with a role that the source does not provide: {missing}"
        )
    table = table[spec.variables()].copy()
    unit, weight = str(spec.one("unit_id")), str(spec.one("weight"))
    empty, repeated = int(table[unit].isna().sum()), int(table[unit].dropna().duplicated().sum())
    if empty or repeated:
        raise DatasetError(f"dataset `{name}`: {empty} rows without a respondent, {repeated} repeated")
    values = pd.to_numeric(table[weight], errors="coerce")
    usable = (values > 0) & np.isfinite(values)
    table = table[usable].assign(**{weight: values[usable].astype(float)}).reset_index(drop=True)
    if table.empty:
        raise DatasetError(f"dataset `{name}`: no respondent has a positive weight")
    cluster, stratum = spec.one("cluster"), spec.one("stratum")
    for role in (cluster, stratum):
        if role and table[role].isna().any():
            raise DatasetError(
                f"dataset `{name}`: `{role}`, part of the survey design, is missing for some rows"
            )
    units = table[cluster] if cluster else table[unit]
    strata = table[stratum] if stratum else pd.Series(0, index=table.index)
    alone = int((units.groupby(strata).nunique() == 1).sum())
    w = table[weight].to_numpy(dtype=float)
    summary: dict[str, Any] = {
        "shape": spec.shape,
        "disclosure": spec.disclosure,
        "rows_read": len(values),
        "rows": len(table),
        "rows_without_weight": int((~usable).sum()),
        "roles": {k: v for k, v in sorted(spec.roles.items())},
        "clusters": int(units.nunique()),
        "strata": int(strata.nunique()),
        "strata_with_one_cluster": alone,
        "population_represented": round(float(w.sum()), 1),
        "effective_size": round(float(w.sum() ** 2 / (w**2).sum()), 1),
    }
    ctx.log(
        "dataset",
        "survey",
        f"survey `{name}` checked: respondents, weights, clusters and strata",
        rows=len(table),
        rows_without_weight=summary["rows_without_weight"],
        clusters=summary["clusters"],
        strata=summary["strata"],
        strata_with_one_cluster=alone,
    )
    return table, summary


def _pseudonymised(
    name: str, spec: DatasetSpec, table: pd.DataFrame, pack: Pack, ctx: Context, vault: Vault
) -> pd.DataFrame:
    """Unit records: identifiers are replaced by pseudonyms and the correspondence goes to the vault.
    The table belongs to the analysis store (zone A), never to the results."""
    unit_var = str(spec.one("unit_id"))
    units = sorted(table[unit_var].astype(str).unique())
    pseudonym = pack.privacy.pseudonym
    seed = vault.identifier_seed(f"{pack.id}|{name}")
    ids = study_identifiers(len(units), pseudonym.prefix, pseudonym.width, seed, False)
    vault.write_table(f"correspondence_{name}", pd.DataFrame({"study_id": ids, unit_var: units}))
    table[unit_var] = table[unit_var].astype(str).map(dict(zip(units, ids, strict=True)))
    order = [unit_var, *([str(spec.one("period"))] if spec.one("period") else [])]
    ctx.log(
        "privacy",
        "pseudonymise",
        "unit identifiers replaced by pseudonyms; correspondence written to the encrypted vault",
        units=len(units),
    )
    return table.sort_values(order, kind="mergesort").reset_index(drop=True)


def corpus_files(spec: DatasetSpec, data_dir: Path) -> list[Path]:
    return sorted({p for pattern in spec.files for p in data_dir.glob(pattern) if p.is_file()})


def corpus_inputs(spec: DatasetSpec, data_dir: Path) -> list[Path]:
    """What the content of a corpus depends on: its files, and the lists of names removed from them."""
    return corpus_files(spec, data_dir) + sorted(
        {p for pattern in spec.names for p in data_dir.glob(pattern) if p.is_file()})


def _corpus(name: str, spec: DatasetSpec, data_dir: Path, out_dir: Path, ctx: Context,
            contributions: list[Contribution]) -> dict[str, Any]:
    """Read a corpus: documents go to the evidence library, contributions to zone A."""
    files = corpus_files(spec, data_dir)
    summary: dict[str, Any] = {"shape": spec.shape, "disclosure": spec.disclosure, "files": len(files)}
    if spec.shape == "document_corpus":
        library = Library(out_dir)
        try:
            entries = [library.add(path) for path in files]
        except DocumentError as exc:
            raise DatasetError(f"dataset `{name}`: {exc}") from exc
        counts = {"documents": len({e["id"] for e in entries}),
                  "passages": sum(e["passages"] for e in entries),
                  "unread_pages": sum(e["unread_pages"] for e in entries)}
        message = f"corpus `{name}` read into the evidence library"
    elif spec.one("text") is None and any(p.suffix.lower() in TABLES for p in files):
        ctx.log("dataset", "corpus", f"corpus `{name}` located and not read: it declares no `text` column",
                files=len(files))
        return {**summary, "prepared": False}
    else:
        try:
            found, counts = read_contributions(name, spec, files, data_dir)
        except QualitativeError as exc:
            raise DatasetError(str(exc)) from exc
        # Numbers run on from one corpus to the next.
        before = len(contributions)
        contributions += [replace(c, id=f"C-{before + i:05d}") for i, c in enumerate(found, start=1)]
        write_contributions(out_dir, contributions)
        message = f"corpus `{name}` read; contact details and declared names removed"
    ctx.log("dataset", "corpus", message, **{**counts, "files": len(files)})
    return {**summary, "prepared": True, **counts}


def prepare_datasets(
    pack: Pack,
    tables: dict[str, pd.DataFrame],
    data_dir: Path,
    out_dir: Path,
    ctx: Context,
    vault: Vault | None = None,
) -> dict[str, Any]:
    """Check and write every dataset other than the registry. Returns the summary by dataset."""
    summaries: dict[str, Any] = {}
    target = out_dir / "results" / DIRECTORY
    contributions: list[Contribution] = []
    for name, spec in pack.datasets.items():
        if spec.registry:
            continue
        ctx.source = name
        if spec.shape in CORPUS_SHAPES:
            summaries[name] = _corpus(name, spec, data_dir, out_dir, ctx, contributions)
            continue
        if spec.shape not in (*AGGREGATE_SHAPES, *UNIT_SHAPES):
            raise DatasetError(f"dataset `{name}`: preparing a `{spec.shape}` dataset is not available yet")
        assert spec.source is not None
        source = tables[spec.source]
        table, summary = (check_survey(name, spec, source, ctx) if spec.shape == "survey"
                          else check_dataset(name, spec, source, pack, ctx))
        where = target
        if spec.shape in UNIT_SHAPES:
            if vault is None:
                raise DatasetError(f"dataset `{name}` holds unit records: a vault directory is needed")
            table = _pseudonymised(name, spec, table, pack, ctx, vault)
            where = out_dir / "store" / DIRECTORY
        where.mkdir(parents=True, exist_ok=True)
        table.to_csv(where / f"{name}.csv", index=False)
        summaries[name] = {**summary, "prepared": True}
    if summaries:
        target.mkdir(parents=True, exist_ok=True)
        (target / "summary.json").write_text(
            json.dumps(summaries, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return summaries
