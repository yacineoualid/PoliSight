"""Facts: what the advisor's table reads. Declared in the intake, or counted in the data.

One `Facts` describes the policy together with one dataset. Counting uses identifiers,
periods, treatment columns and whether an outcome is recorded; it never reads the value
of an outcome measured after the start of the policy.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pandas as pd

from polisight.core.datasets import DatasetSpec
from polisight.core.pack import Pack
from polisight.core.policy import PolicySpec
from polisight.core.rules import evaluate
from polisight.library.store import Library
from polisight.prep.datasets import DIRECTORY, period_of, to_periods
from polisight.qualitative.codebook import approved
from polisight.qualitative.records import MIN_SAMPLE, human_coding

CYCLE = {"quarter": 4, "month": 12, "week": 52, "day": 365}


@dataclass(frozen=True)
class Facts:
    # ---- intake
    mechanism: str = "undeclared"
    compliance: str = "full"
    randomisation_level: str = "unit"
    rollout_order: str = "unknown"
    criteria_recorded: bool = False
    announced_before_start: bool = False
    start_declared: bool = False
    concurrent_events: int = 0
    shared_cutoff: bool = False
    costs_declared: bool = False
    # ---- the dataset looked at
    dataset: str = ""
    shape: str = ""
    comparison_units: bool = False  # units or places not covered are recorded
    n_treated: int = 0
    n_comparison: int = 0
    cluster_role: bool = False
    clusters_treated: int = 0
    clusters_comparison: int = 0
    treatment_received_recorded: bool = False
    outcome_after: bool = False
    outcome_before: bool = False
    covariates_before: int = 0
    pre_periods: int = 0
    post_periods: int = 0
    entry_dates: int = 0
    never_treated: int = 0
    untreated_while_others_treated: bool = False
    reversals: int = 0
    running_variable: bool = False
    running_values_each_side: int = 0
    n_each_side: int = 0
    n_in_bandwidth: int = 0  # on the smaller side, within the bandwidth a fit would start from
    treatment_jump: float = 1.0  # difference in the share treated across the cut-off
    treated_places: int = 0
    donor_places: int = 0
    series_points_before: int = 0
    series_points_after: int = 0
    seasonal: bool = False
    full_cycles_before: int = 0
    comparison_series: bool = False
    # ---- other methods
    unit_registry: bool = False
    rule_variables_recorded: bool = False
    covers_non_beneficiaries: bool = False
    validated_impact_finding: bool = False
    outcome_value_declared: bool = False
    documents: int = 0
    contributions: int = 0
    codebook_approved: bool = False
    agreement_sample_coded: bool = False


def intake_facts(pack: Pack) -> Facts:
    return policy_facts(pack.policy, pack.has_registry)


def policy_facts(policy: PolicySpec, unit_registry: bool) -> Facts:
    """What the declaration of the policy says, before any data."""
    assignment, timing = policy.assignment, policy.timing
    return Facts(
        mechanism=assignment.mechanism,
        compliance=assignment.threshold.compliance
        if assignment.threshold
        else (assignment.randomisation.compliance if assignment.randomisation else "full"),
        randomisation_level=assignment.randomisation.level if assignment.randomisation else "unit",
        rollout_order=assignment.rollout.order_decided_by if assignment.rollout else "unknown",
        criteria_recorded=bool(assignment.selection and assignment.selection.criteria_recorded),
        announced_before_start=bool(timing.announced and timing.start and timing.announced < timing.start),
        start_declared=timing.start is not None,
        concurrent_events=len(policy.concurrent_events),
        shared_cutoff=bool(assignment.threshold and assignment.threshold.shared_with),
        costs_declared=bool(policy.costs and policy.costs.items),
        unit_registry=unit_registry,
    )


def dataset_path(run_dir: Path, name: str, spec: DatasetSpec) -> Path:
    if spec.registry:
        return run_dir / "store" / "study_table.csv"
    zone = "results" if spec.disclosure != "unit_records" else "store"
    return run_dir / zone / DIRECTORY / f"{name}.csv"


def _binary(values: pd.Series) -> pd.Series:
    return pd.to_numeric(values, errors="coerce").fillna(0) > 0


def _cross_section(base: Facts, pack: Pack, spec: DatasetSpec, table: pd.DataFrame) -> Facts:
    facts = base
    treatment = spec.one("treatment")
    outcomes = spec.many("outcome")
    after = [name for name in outcomes if name in spec.measured_after]
    before = [name for name in outcomes if name not in spec.measured_after]
    if treatment:
        treated = _binary(table[treatment])
        facts = replace(
            facts,
            comparison_units=bool((~treated).any()),
            n_treated=int(treated.sum()),
            n_comparison=int((~treated).sum()),
            # In an experiment `treatment` is the assignment; what was received is another variable.
            treatment_received_recorded=pack.policy.assignment.mechanism != "randomised"
            or spec.one("treatment_received") is not None,
        )
        cluster = spec.one("cluster")
        if cluster:
            share = treated.groupby(table[cluster]).mean()
            facts = replace(
                facts,
                cluster_role=True,
                clusters_treated=int((share > 0).sum()),
                clusters_comparison=int((share == 0).sum()),
            )
        facts = replace(
            facts,
            outcome_after=any(
                table.loc[treated, name].notna().any() and table.loc[~treated, name].notna().any()
                for name in after
            ),
            outcome_before=any(
                table.loc[treated, name].notna().any() and table.loc[~treated, name].notna().any()
                for name in before
            ),
        )
    else:
        facts = replace(facts, n_treated=len(table), outcome_after=bool(after), outcome_before=bool(before))
    if treatment and facts.outcome_before and facts.outcome_after:
        facts = replace(facts, pre_periods=1, post_periods=1, entry_dates=1)
    running = spec.one("running_variable")
    threshold = pack.policy.assignment.threshold
    if running and threshold is not None:
        score = pd.to_numeric(table[running], errors="coerce").dropna()
        window = float(score.std()) if len(score) > 1 else 0.0
        at_below = (threshold.side == "below") == threshold.cutoff_included
        under = score <= threshold.cutoff if at_below else score < threshold.cutoff
        below = score[under & (score >= threshold.cutoff - window)]
        above = score[~under & (score <= threshold.cutoff + window)]
        # Rule of thumb for the bandwidth: it reads the score only, never an outcome.
        narrow = 2.576 * window * max(len(score), 1) ** (-1 / 5)
        jump = 1.0
        if treatment and len(below) and len(above):
            received = _binary(table[treatment])
            jump = abs(float(received.loc[below.index].mean() - received.loc[above.index].mean()))
        facts = replace(
            facts,
            running_variable=True,
            n_each_side=int(min(len(below), len(above))),
            n_in_bandwidth=int(
                min((side - threshold.cutoff).abs().le(narrow).sum() for side in (below, above))
            ),
            running_values_each_side=int(min(below.nunique(), above.nunique())),
            treatment_jump=round(jump, 3),
            comparison_units=bool(len(below) and len(above)) or facts.comparison_units,
        )
    return replace(facts, covariates_before=len(spec.many("covariate")))


def _rule_facts(facts: Facts, pack: Pack, spec: DatasetSpec, table: pd.DataFrame) -> Facts:
    """Can the declared rule be applied to these units, and do they include some it leaves out?"""
    applies = pack.policy.applies_to
    needed = applies.eligibility.variables() if applies else []
    if not needed or not set(needed) <= set(spec.variables()) or not set(needed) <= set(table.columns):
        return facts
    assert applies is not None and applies.eligibility.rule is not None
    outside = int(evaluate(applies.eligibility.rule, table).no.sum())
    return replace(
        facts,
        rule_variables_recorded=True,
        covers_non_beneficiaries=facts.comparison_units or outside >= pack.privacy.min_cell,
    )


def entries(spec: DatasetSpec, table: pd.DataFrame, entity: str, ordinal: pd.Series) -> pd.Series | None:
    """Period in which each unit enters, missing for those that never do. None when nothing records it."""
    assert spec.period is not None
    start_role, treatment_role = spec.one("treatment_start"), spec.one("treatment")
    if start_role:
        raw = table.groupby(entity)[start_role].first()
        known = raw.dropna()
        first = pd.Series(float("nan"), index=raw.index)
        if len(known):
            first.loc[known.index] = to_periods(known, spec.period.frequency).map(lambda p: p.ordinal)
        return first
    if treatment_role:
        inside = _binary(table[treatment_role])
        return ordinal[inside].groupby(table.loc[inside, entity]).min().reindex(table[entity].unique())
    return None


def _panel(base: Facts, pack: Pack, spec: DatasetSpec, table: pd.DataFrame) -> Facts:
    assert spec.period is not None
    entity = spec.one("place_id") or spec.one("unit_id")
    assert entity is not None
    periods = to_periods(table[str(spec.one("period"))], spec.period.frequency)
    ordinal = periods.map(lambda p: p.ordinal)
    all_periods = sorted(ordinal.unique())
    treatment_role = spec.one("treatment")
    reversals = 0
    first = entries(spec, table, entity, ordinal)
    if treatment_role and not spec.one("treatment_start"):
        ordered = table.assign(_o=ordinal, _t=_binary(table[treatment_role]).astype(int)).sort_values(
            [entity, "_o"])
        reversals = int((ordered.groupby(entity)["_t"].diff() < 0).groupby(ordered[entity]).any().sum())
    if first is None:
        start = pack.policy.timing.start
        cut = period_of(start, spec.period.frequency).ordinal if start else None
        pre = sum(p < cut for p in all_periods) if cut is not None else 0
        return replace(
            base,
            pre_periods=pre,
            post_periods=len(all_periods) - pre if cut is not None else 0,
            outcome_after=False,
            outcome_before=False,
            covariates_before=len(spec.many("covariate")),
        )
    treated = first.notna()
    dates = sorted(first.dropna().unique())
    earliest = dates[0] if dates else None
    pre = sum(p < earliest for p in all_periods) if earliest is not None else 0
    post = len(all_periods) - pre if earliest is not None else 0
    complete = table.assign(_o=ordinal).groupby(entity)["_o"].nunique() == len(all_periods)
    never = int((~treated).sum())
    facts = replace(
        base,
        comparison_units=never > 0 or len(dates) > 1,
        n_treated=int(treated.sum()),
        n_comparison=never,
        pre_periods=pre,
        post_periods=post,
        entry_dates=len(dates),
        never_treated=never,
        untreated_while_others_treated=never > 0 or len(dates) > 1,
        reversals=reversals,
        outcome_after=bool(spec.many("outcome")) and post > 0,
        outcome_before=bool(spec.many("outcome")) and pre > 0,
        covariates_before=len(spec.many("covariate")),
        treatment_received_recorded=True,
    )
    cluster = spec.one("cluster")
    if cluster:
        by_cluster = pd.DataFrame({"c": table.groupby(entity)[cluster].first(), "t": treated})
        share = by_cluster.groupby("c")["t"].mean()
        facts = replace(
            facts,
            cluster_role=True,
            clusters_treated=int((share > 0).sum()),
            clusters_comparison=int((share == 0).sum()),
        )
    if spec.shape == "place_panel":
        facts = replace(
            facts,
            treated_places=int(treated.sum()),
            donor_places=int((~treated & complete.reindex(treated.index).fillna(False)).sum()),
            cluster_role=True,
            clusters_treated=int(treated.sum()),
            clusters_comparison=never,
        )
    return facts


def _series(base: Facts, pack: Pack, spec: DatasetSpec, table: pd.DataFrame) -> Facts:
    assert spec.period is not None
    periods = to_periods(table[str(spec.one("period"))], spec.period.frequency)
    start = pack.policy.timing.start
    if start is None:
        return replace(base, series_points_before=0, series_points_after=0)
    cut = period_of(start, spec.period.frequency)
    before = int((periods.map(lambda p: p < cut)).sum())
    cycle = CYCLE.get(spec.period.frequency)
    return replace(
        base,
        series_points_before=before,
        series_points_after=len(periods) - before,
        seasonal=cycle is not None,
        full_cycles_before=before // cycle if cycle else 0,
        comparison_series=bool(spec.many("covariate")),
        outcome_after=len(periods) - before > 0,
        outcome_before=before > 0,
    )


def dataset_facts(pack: Pack, run_dir: Path, name: str) -> Facts:
    """Facts of the policy with one prepared dataset."""
    spec = pack.datasets[name]
    base = replace(intake_facts(pack), dataset=name, shape=spec.shape)
    if spec.shape in ("document_corpus", "qualitative_corpus"):
        summary = run_dir / "results" / DIRECTORY / "summary.json"
        counts = json.loads(summary.read_text(encoding="utf-8")).get(name, {}) if summary.exists() else {}
        if spec.shape == "document_corpus":
            # Documents added by hand after the preparation count as well.
            return replace(base, documents=len(Library(run_dir).documents))
        person = human_coding(run_dir)
        return replace(
            base,
            contributions=int(counts.get("contributions", 0)),
            codebook_approved=approved(run_dir) is not None,
            agreement_sample_coded=person is not None and len(person["codes"]) >= MIN_SAMPLE,
        )
    path = dataset_path(run_dir, name, spec)
    if not path.exists():
        return base
    table = pd.read_csv(path)
    if spec.shape in ("unit_cross_section", "survey"):
        return _rule_facts(_cross_section(base, pack, spec, table), pack, spec, table)
    if spec.shape in ("unit_panel", "place_panel"):
        return _panel(base, pack, spec, table)
    if spec.shape == "time_series":
        return _series(base, pack, spec, table)
    return base


def comparison_pool_facts(facts: Facts, readiness: dict[str, Any], covariates: int) -> Facts:
    """Add what a declared comparison pool brings. The pool is never stored: its counts come from
    the readiness assessment, which read it in memory."""
    status = {c["id"]: c["status"] for c in readiness["conditions"]}
    if status.get("comparison") != "met":
        return facts
    pool = int(readiness["pool_units"])
    return replace(
        facts,
        comparison_units=True,
        n_comparison=pool,
        covariates_before=covariates,
        outcome_after=status.get("outcome") == "met",
        outcome_before=status.get("baseline") == "met",
        pre_periods=1 if status.get("baseline") == "met" else 0,
        post_periods=1 if status.get("outcome") == "met" else 0,
        entry_dates=1,
    )
