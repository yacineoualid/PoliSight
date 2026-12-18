"""The four validation filters (§4.3.5).

Three are evaluated by the pipeline from recorded evidence. The fourth, expert
review, is always pending here: only a named reviewer can accept a result.
"""

from __future__ import annotations

from polisight.findings.model import FilterResult, Filters


def segmentation_filters(*, silhouette: float, smallest_segment: int, min_cell: int,
                         stability_mean: float, stability_sd: float, min_stability: float,
                         triangulation: list[dict[str, object]],
                         traits: dict[str, list[str]]) -> Filters:
    statistical = FilterResult(
        status="pass" if silhouette > 0 and smallest_segment >= min_cell else "fail",
        evidence=[f"mean silhouette {silhouette:.3f}",
                  f"smallest segment has at least {min_cell} units"
                  if smallest_segment >= min_cell else "a segment is under the minimum cell"],
    )
    pairs = "; ".join(f"{t['pair']} ARI {float(t['ari']):.3f}" for t in triangulation)  # type: ignore[arg-type]
    robustness = FilterResult(
        status="pass" if stability_mean >= min_stability else "fail",
        evidence=[f"stability under resampling {stability_mean:.3f} ± {stability_sd:.3f} "
                  f"(threshold {min_stability:.2f})", f"agreement between methods: {pairs}"],
    )
    without = sorted(name for name, found in traits.items() if not found)
    interpretability = FilterResult(
        status="fail" if without else "pass",
        evidence=[f"segments without a distinguishing trait: {', '.join(without)}"] if without
        else ["every segment departs from the population on at least one original variable"],
        decided_by="automatic screen; the analyst confirms",
    )
    return Filters(statistical=statistical, robustness=robustness,
                   interpretability=interpretability)


def descriptive_filters(*, n: int, min_cell: int, robustness_evidence: list[str] | None = None,
                        robust: bool | None = None, interpretable: bool = True) -> Filters:
    """Filters of a descriptive result (a rate, a composition, a profile)."""
    if robust is None:
        robustness = FilterResult(status="not_assessed",
                                  evidence=robustness_evidence or ["descriptive statistic"])
    else:
        robustness = FilterResult(status="pass" if robust else "fail",
                                  evidence=robustness_evidence or [])
    return Filters(
        statistical=FilterResult(status="pass" if n >= min_cell else "fail",
                                 evidence=[f"computed on {n} units" if n >= min_cell
                                           else "computed on fewer units than the minimum cell"]),
        robustness=robustness,
        interpretability=FilterResult(status="pass" if interpretable else "fail",
                                      evidence=["read on original variables"],
                                      decided_by="automatic screen; the analyst confirms"),
    )
