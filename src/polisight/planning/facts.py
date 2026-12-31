"""The facts that the advisor's table reads, from what is expected instead of what a file holds.

What is not declared counts as absent: the verdict then says what to record. A test compares these facts with
those counted in the shipped packs.
"""

from __future__ import annotations

from dataclasses import replace

from polisight.advisor.facts import CYCLE, Facts, policy_facts
from polisight.advisor.thresholds import Thresholds
from polisight.core.policy import PolicySpec
from polisight.planning.declared import SHAPES, Expected, Planned, Version


def _sides(facts: Facts, file: Expected) -> Facts:
    inside, outside = file.inside or 0, file.outside or 0
    facts = replace(facts, n_treated=inside, n_comparison=outside, comparison_units=outside > 0,
                    covariates_before=len(file.named("covariate", "before", "both")))
    if file.groups_inside is None and file.groups_outside is None:
        return facts
    return replace(facts, cluster_role=True, clusters_treated=file.groups_inside or 0,
                   clusters_comparison=file.groups_outside or 0)


def _once(facts: Facts, file: Expected, policy: PolicySpec, limits: Thresholds) -> Facts:
    """A row by unit: a register, or a survey."""
    facts, assignment = _sides(facts, file), policy.assignment
    scored = assignment.threshold is not None and bool(file.named("running_variable"))
    both = bool(file.inside) and bool(file.outside)
    before = both and bool(file.named("outcome", "before", "both"))
    after = both and bool(file.named("outcome", "after", "both"))
    facts = replace(
        facts, outcome_before=before, outcome_after=after,
        treatment_received_recorded=assignment.mechanism != "randomised" or bool(
            file.named("treatment_received")))
    if before and after:
        facts = replace(facts, pre_periods=1, post_periods=1, entry_dates=1)
    if scored:
        near = file.near or 0
        facts = replace(facts, running_variable=True, n_each_side=near, n_in_bandwidth=near,
                        running_values_each_side=limits.min_running_values if file.graded else 0,
                        comparison_units=near > 0 or facts.comparison_units)
    applies = policy.applies_to
    needed = applies.eligibility.variables() if applies else []
    if needed and set(needed) <= {r.name for r in file.records}:
        facts = replace(facts, rule_variables_recorded=True, covers_non_beneficiaries=facts.comparison_units)
    return facts


def _over_time(facts: Facts, file: Expected) -> Facts:
    """Units or places followed over periods."""
    facts = _sides(facts, file)
    before, after, never = file.before or 0, file.after or 0, file.outside or 0
    entries = file.waves if file.inside else 0
    outcome = bool(file.named("outcome"))
    facts = replace(
        facts, comparison_units=never > 0 or entries > 1, never_treated=never, entry_dates=entries,
        untreated_while_others_treated=never > 0 or entries > 1, pre_periods=before, post_periods=after,
        reversals=int(file.leave), outcome_before=outcome and before > 0, outcome_after=outcome and after > 0,
        treatment_received_recorded=True)
    if file.shape == "place_panel":
        facts = replace(facts, treated_places=file.inside or 0, donor_places=never, cluster_role=True,
                        clusters_treated=file.inside or 0, clusters_comparison=never)
    return facts


def _series(facts: Facts, file: Expected, policy: PolicySpec) -> Facts:
    if policy.timing.start is None:
        return facts
    before, after, cycle = file.before or 0, file.after or 0, CYCLE.get(file.frequency or "")
    return replace(facts, series_points_before=before, series_points_after=after, seasonal=cycle is not None,
                   full_cycles_before=before // cycle if cycle else 0,
                   comparison_series=bool(file.named("covariate")), outcome_before=before > 0,
                   outcome_after=after > 0)


def expected_facts(file: Expected, policy: PolicySpec, limits: Thresholds, *, registry: bool = False
                   ) -> Facts:
    """Facts of the policy with one expected file."""
    base = replace(policy_facts(policy, registry), dataset=file.id, shape=SHAPES.get(file.shape, file.shape))
    if file.shape in ("register", "survey"):
        return _once(base, file, policy, limits)
    if file.shape in ("unit_panel", "place_panel"):
        return _over_time(base, file)
    if file.shape == "time_series":
        return _series(base, file, policy)
    if file.shape == "documents":
        return replace(base, documents=file.inside or 1)
    return replace(base, contributions=file.inside or 0)


def version_facts(plan: Planned, version: Version, limits: Thresholds) -> tuple[dict[str, Facts], Facts]:
    """Facts by expected file, and those of the policy alone."""
    policy = plan.of(version)
    registry = any(f.shape == "register" for f in version.files)
    facts = {f.id: expected_facts(f, policy, limits, registry=registry) for f in version.files}
    documents = sum(f.documents for f in facts.values())
    contributions = sum(f.contributions for f in facts.values())
    valued = any(o.value is not None for o in plan.economics.outcomes)
    facts = {name: replace(item, documents=documents, contributions=contributions,
                           outcome_value_declared=valued) for name, item in facts.items()}
    return facts, policy_facts(policy, registry)
