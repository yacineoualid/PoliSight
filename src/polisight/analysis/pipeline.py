"""Analysis pipeline: from a prepared run to candidate findings (chapter 6 of the thesis).

Reads the analysis store of a run directory, computes the structure
(segments, atypical cases, cohort dynamics, topics), applies the validation
filters, and writes:

- `store/`     unit-level results (segment of each unit, flags, projection): analysts only;
- `results/`   aggregate tables before disclosure control;
- `findings.json`  findings with their statistics, filters and limits.

Nothing here estimates a causal effect, and no unit is labelled.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score

from polisight.analysis import anomalies as an
from polisight.analysis import describe, topics
from polisight.analysis.projection import project
from polisight.analysis.segmentation import (
    Segmentation,
    borderline_units,
    canonical_names,
    choose_k,
    k_selection_table,
    segment,
    stability,
)
from polisight.core.journal import Journal
from polisight.core.pack import Pack
from polisight.findings.model import (
    Filters,
    Finding,
    Function,
    Statistic,
    StatisticBuilder,
    resolve_status,
)
from polisight.validation.filters import descriptive_filters, segmentation_filters

ID = "study_id"


class AnalysisError(RuntimeError):
    pass


@dataclass
class AnalysisResult:
    run_id: str
    mode: str
    k: int
    k_table: pd.DataFrame
    stabilities: pd.DataFrame
    segmentation: Segmentation
    segments: pd.Series
    profiles: pd.DataFrame
    anomalies_by_segment: pd.DataFrame
    anomaly_flags: pd.DataFrame
    sensitivity: dict[float, int]
    extra_anomalies: dict[str, dict[str, int]]
    anomaly_profile: pd.DataFrame
    composition: pd.DataFrame
    topic_model: topics.TopicModel | None
    findings: list[Finding]
    limits: list[dict[str, str]]
    summary: dict[str, Any] = field(default_factory=dict)


class _FindingFactory:
    def __init__(self, pack: Pack, run_id: str, provenance: dict[str, Any]) -> None:
        self.pack, self.run_id, self.provenance = pack, run_id, provenance
        self.findings: list[Finding] = []

    def stats(self) -> StatisticBuilder:
        return StatisticBuilder(f"F-{len(self.findings) + 1:04d}", self.pack.privacy.min_cell)

    def add(self, kind: str, functions: list[Function], en: str, fr: str, stats: StatisticBuilder,
            filters: Filters, *, subject: dict[str, Any] | None = None,
            robustness: dict[str, Any] | None = None, reason: str = "",
            limits: list[str] | None = None, questions: list[str] | None = None,
            quotes: list[Statistic] | None = None) -> Finding:
        # `quotes`: the statistics whose numbers the sentence states. If one of them is
        # withheld by the minimum cell rule, the sentence is withheld with it.
        withheld = any(q.suppressed for q in quotes or [])
        if withheld:
            en, fr = WITHHELD_STATEMENT
        finding = Finding(
            id=stats.finding_id, study_id=self.pack.id, run_id=self.run_id, kind=kind,
            status=resolve_status(kind, filters), functions=functions,
            statement={"template": f"{kind}.v1", "text": {"en": en, "fr": fr},
                       "withheld": withheld},
            subject=subject or {}, statistics=stats.items, robustness=robustness or {},
            filters=filters, reason=reason, limits=limits or [], expert_questions=questions or [],
            disclosure=stats.disclosure(), provenance=self.provenance,
        )
        self.findings.append(finding)
        return finding


WITHHELD_STATEMENT = (
    "This result rests on a group of fewer units than the minimum cell size; its figures "
    "are withheld.",
    "Ce résultat repose sur un groupe plus petit que la taille minimale de cellule ; ses "
    "chiffres ne sont pas communiqués.",
)


def _pct(value: float) -> str:
    return f"{value:.1f} %"


def _load(run_dir: Path, pack: Pack) -> tuple[dict[str, Any], pd.DataFrame, dict[str, pd.DataFrame],
                                              pd.DataFrame | None]:
    registry_path = run_dir / "registry.json"
    if not registry_path.is_file():
        raise AnalysisError("not a PoliSight run directory (no registry.json); run `prepare` first")
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    if registry["pack"]["id"] != pack.id:
        raise AnalysisError("this run was prepared with another study pack")
    study = pd.read_csv(run_dir / "store" / "study_table.csv").set_index(ID)
    spaces = {name: pd.read_csv(run_dir / "store" / f"space_{name}.csv", index_col=0)
              for name in pack.spaces}
    corpus_path = run_dir / "store" / "corpus.csv"
    corpus = pd.read_csv(corpus_path) if corpus_path.is_file() else None
    return registry, study, spaces, corpus


def _cohort_diagnostic(x: pd.DataFrame, labels: np.ndarray, k: int, pack: Pack,
                       seed: int) -> dict[str, Any] | None:
    """Agreement between the partition and the one obtained without the cohort variable.

    The cohort is a feature of the space, so cohort compositions are partly built in
    (SPEC quirk P7). This number tells the reader how much.
    """
    if pack.cohort is None:
        return None
    column = f"{pack.cohort.variable}_r"
    if column not in x.columns:
        return None
    without = x.drop(columns=[column]).to_numpy()
    other = KMeans(n_clusters=k, n_init=pack.analysis.segmentation.n_init,
                   random_state=seed).fit(without).labels_
    return {"excluded_variable": pack.cohort.variable,
            "ari_with_retained_partition": float(adjusted_rand_score(labels, other))}


def analyse(run_dir: Path, pack: Pack, *, with_umap: bool = False) -> AnalysisResult:
    """Run the analysis on a prepared run directory and write its results."""
    run_dir = run_dir.resolve()
    registry, study, spaces, corpus = _load(run_dir, pack)
    mode, seed, run_id = registry["mode"], int(registry["seed"]), registry["run_id"]
    legacy = mode == "replication"
    spec = pack.analysis
    min_cell = pack.privacy.min_cell
    journal = Journal()
    factory = _FindingFactory(pack, run_id, {
        "data_hash": registry["data_hash"], "pack_hash": registry["pack"]["hash"],
        "code_version": registry["code_version"], "seed": seed, "mode": mode})

    def log(step: str, operation: str, message: str, **counts: int | float) -> None:
        journal.log(step, "analysis", operation, message, counts=counts)

    # ------------------------------------------------------------ segmentation
    space_name = spec.segmentation.space or next(iter(pack.spaces))
    x = spaces[space_name]
    xv = x.to_numpy()
    n = len(x)
    k_table = k_selection_table(xv, spec.segmentation, seed)
    log("segmentation", "k_selection", "indices computed for each k of the range",
        k_min=spec.segmentation.k_range[0], k_max=spec.segmentation.k_range[1])
    candidates = list(spec.segmentation.candidates)
    forced = (pack.replication.k if legacy and pack.replication else None) or spec.segmentation.k
    if forced is not None and forced not in candidates:
        candidates.append(forced)
    stab = [stability(xv, k, spec.segmentation, seed) for k in candidates]
    stabilities = pd.DataFrame(stab)
    k = forced if forced is not None else choose_k(
        stab, dict(zip(k_table["k"].astype(int), k_table["silhouette"].astype(float), strict=True)))
    log("segmentation", "stability", "stability under resampling computed for candidate k",
        candidates=len(candidates), resamples=spec.segmentation.stability_resamples, retained_k=k)
    seg = segment(xv, k, spec.segmentation, seed)
    for note in seg.notes:
        log("segmentation", "subsample", note)
    names = canonical_names(seg.kmeans, xv)
    segments = pd.Series([names[int(j)] for j in seg.kmeans], index=x.index, name="segment")
    borderline = borderline_units(seg, spec.segmentation.borderline_probability)
    table = study.loc[x.index]
    profiles = describe.segment_profiles(table, segments, pack)
    traits = describe.distinguishing_traits(profiles, table, pack)
    chosen = next(s for s in stab if s["k"] == k)
    diagnostic = _cohort_diagnostic(x, seg.kmeans, k, pack, seed)
    sizes = segments.value_counts()
    log("segmentation", "segment", f"k-means, Ward and Gaussian mixture fitted at k={k}",
        units=n, borderline_units=int(borderline.sum()))

    filters = segmentation_filters(
        silhouette=seg.silhouette, smallest_segment=int(sizes.min()), min_cell=min_cell,
        stability_mean=chosen["ari_mean"], stability_sd=chosen["ari_sd"],
        min_stability=spec.segmentation.min_stability, triangulation=seg.triangulation,
        traits=traits)
    stats = factory.stats()
    stats.add("segments", k)
    stats.add("mean_silhouette", seg.silhouette, denominator_n=n)
    stats.add("stability_ari_mean", chosen["ari_mean"])
    stats.add("stability_ari_sd", chosen["ari_sd"])
    stats.add("borderline_share", 100 * borderline.mean(), unit="%",
              numerator_n=int(borderline.sum()), denominator_n=n, digits=1)
    for name in sorted(sizes.index):
        stats.add("segment_share", 100 * sizes[name] / n, unit="%", group=name,
                  numerator_n=int(sizes[name]), denominator_n=n, digits=1)
    stable = filters.robustness.status == "pass"
    overlap = seg.silhouette < 0.25
    factory.add(
        "segment_structure", ["allocation", "steering"],
        f"The {n} units divide into {k} segments. The partition is "
        f"{'stable' if stable else 'not stable enough'} under resampling (adjusted Rand index "
        f"{chosen['ari_mean']:.3f} ± {chosen['ari_sd']:.3f}, threshold "
        f"{spec.segmentation.min_stability:g}). The mean silhouette is {seg.silhouette:.3f}"
        f"{': segments overlap' if overlap else ''}. Segments are a reading grid of the "
        "population, not categories with rights attached.",
        f"Les {n} unités se répartissent en {k} segments. La partition "
        f"{'est stable' if stable else 'n’est pas assez stable'} au rééchantillonnage (indice "
        f"de Rand ajusté {chosen['ari_mean']:.3f} ± {chosen['ari_sd']:.3f}, seuil "
        f"{spec.segmentation.min_stability:g}). La silhouette moyenne est de "
        f"{seg.silhouette:.3f}{' : les segments se recouvrent' if overlap else ''}. Les "
        "segments constituent une grille de lecture de la population, non des catégories "
        "ouvrant des droits.",
        stats, filters, subject={"structure": "segmentation", "space": space_name, "k": k},
        robustness={"stability": chosen, "triangulation": seg.triangulation, "pca": seg.pca,
                    "gmm_full_covariance": seg.gmm_full, "cohort_diagnostic": diagnostic},
        limits=["L-overlap", "L-no-counterfactual", "L-expert-pending"],
        questions=["Do these segments correspond to profiles you recognise in the field?",
                   "What name would you give to each segment?"])
    structure_ok = factory.findings[-1].status != "rejected"

    # Candidates that were not retained are kept, with their reason (fidelity principle).
    for other in stab:
        if other["k"] == k:
            continue
        stats = factory.stats()
        stats.add("segments", other["k"])
        stats.add("stability_ari_mean", other["ari_mean"])
        stats.add("stability_ari_sd", other["ari_sd"])
        rejected = segmentation_filters(
            silhouette=float(k_table.loc[k_table["k"] == other["k"], "silhouette"].iloc[0])
            if (k_table["k"] == other["k"]).any() else 0.0,
            smallest_segment=min_cell, min_cell=min_cell, stability_mean=-1.0,
            stability_sd=other["ari_sd"], min_stability=0.0, triangulation=[], traits={})
        rejected.robustness.evidence = [
            f"k={other['k']}: stability {other['ari_mean']:.3f} ± {other['ari_sd']:.3f}; "
            f"the retained k={k} has {chosen['ari_mean']:.3f} ± {chosen['ari_sd']:.3f}"]
        factory.add(
            "segment_structure", ["allocation", "steering"],
            f"A partition into {other['k']} segments was examined and not retained.",
            f"Une partition en {other['k']} segments a été examinée et n'a pas été retenue.",
            stats, rejected, subject={"structure": "segmentation", "space": space_name,
                                      "k": other["k"]},
            reason="not the most stable candidate" if forced is None
            else "another k is fixed by the study configuration")

    full = seg.gmm_full
    if not full.get("converged", False) or int(full.get("smallest_component", min_cell)) < min_cell:  # type: ignore[call-overload]
        stats = factory.stats()
        factory.add(
            "method_artefact", ["vigilance"],
            "A Gaussian mixture with full covariance does not give a usable partition on this "
            "space (it fails to converge or isolates a handful of units). The diagonal mixture "
            "is used for triangulation.",
            "Un mélange gaussien à covariance pleine ne donne pas de partition exploitable sur "
            "cet espace (non-convergence ou isolement de quelques unités). Le mélange diagonal "
            "est utilisé pour la triangulation.",
            stats, descriptive_filters(n=n, min_cell=min_cell),
            subject={"structure": "segmentation", "method": "gmm_full"},
            reason="method artefact: full covariance on a space with many indicator columns")

    # ---------------------------------------------------------------- profiles
    if structure_ok:
        for name in sorted(sizes.index):
            stats = factory.stats()
            part = profiles[profiles["segment"] == name]
            size = stats.add("size", 100 * sizes[name] / n, unit="%", group=name,
                             numerator_n=int(sizes[name]), denominator_n=n, digits=1)
            for row in part.itertuples():
                stats.add(f"{row.variable}:{row.statistic}", row.value,
                          unit="%" if row.statistic != "median" else "",
                          group=f"{name}|{row.category}" if row.category else name,
                          numerator_n=int(row.cell_n), denominator_n=int(row.n), digits=2)
            listed = ", ".join(traits[name][:8]) or "no variable"
            factory.add(
                "segment_profile", ["allocation"],
                f"Segment {name} holds {int(sizes[name])} units ({_pct(100 * sizes[name] / n)}). "
                f"It departs from the population on: {listed}.",
                f"Le segment {name} regroupe {int(sizes[name])} unités "
                f"({_pct(100 * sizes[name] / n)}). Il se distingue de la population sur : {listed}.",
                stats, descriptive_filters(n=int(sizes[name]), min_cell=min_cell,
                                           interpretable=bool(traits[name])),
                subject={"structure": "segmentation", "segment": name, "traits": traits[name]},
                questions=[f"Does the profile of {name} match firms or people you know?"],
                quotes=[size])

        # ------------------------------------------------ exposure to instruments
        for variable in spec.instruments:
            stats = factory.stats()
            overall = stats.add("rate", 100 * table[variable].mean(), unit="%", group="all",
                                numerator_n=int(table[variable].sum()), denominator_n=n, digits=1)
            shown = []
            quoted = [overall]
            for name in sorted(sizes.index):
                part_table = table[segments == name]
                item = stats.add("rate", 100 * part_table[variable].mean(), unit="%", group=name,
                                 numerator_n=int(part_table[variable].sum()),
                                 denominator_n=len(part_table), digits=1)
                if item.value is not None:
                    shown.append((item.value, name))
            for dimension in pack.equity_dimensions:
                for category, part_table in table.groupby(dimension):
                    stats.add("rate", 100 * part_table[variable].mean(), unit="%",
                              group=f"{dimension}={category}",
                              numerator_n=int(part_table[variable].sum()),
                              denominator_n=len(part_table), digits=1)
            if len(shown) >= 2:
                low, high = min(shown), max(shown)
                en = (f"`{variable}`: the rate ranges from {_pct(low[0])} in {low[1]} to "
                      f"{_pct(high[0])} in {high[1]}, for {_pct(overall.value or 0)} in the "
                      "population. This describes exposure; it says nothing of an effect.")
                fr = (f"`{variable}` : le taux va de {_pct(low[0])} dans {low[1]} à "
                      f"{_pct(high[0])} dans {high[1]}, pour {_pct(overall.value or 0)} dans la "
                      "population. Il s'agit d'une exposition, non d'un effet.")
            else:
                en = (f"`{variable}`: rates by segment rest on too few units to be shown.")
                fr = (f"`{variable}` : les taux par segment reposent sur trop peu d'unités pour "
                      "être affichés.")
            factory.add("exposure_asymmetry", ["allocation"], en, fr, stats,
                        descriptive_filters(n=int(table[variable].sum()), min_cell=min_cell),
                        subject={"structure": "segmentation", "variable": variable,
                                 "equity_dimensions": pack.equity_dimensions},
                        limits=["L-no-counterfactual"],
                        questions=["Is this difference in exposure known, and is it intended?"],
                        quotes=quoted if len(shown) >= 2 else [])

    # --------------------------------------------------------------- anomalies
    flags, by_segment = an.detect_by_segment(x, segments, spec.anomalies, seed)
    band = an.sensitivity_band(x, segments, spec.anomalies, seed)
    total = int(flags["concordant"].sum())
    profile_variables = spec.anomalies.profile or (
        pack.representation.log1p_then_robust + pack.representation.robust
        + pack.representation.binary)
    anomaly_profile = an.aggregate_profile(table, flags["concordant"], profile_variables)
    unexamined = [str(name) for name in by_segment.loc[by_segment["eps"].isna(), "segment"]]
    log("anomalies", "detect", "three detectors run inside each segment; two-of-three rule",
        segments=len(by_segment), rates_tested=len(band), segments_too_small=len(unexamined))
    for artefact in an.artefacts(by_segment, spec.anomalies):
        stats = factory.stats()
        flagged = stats.add("flagged_share", 100 * float(artefact["share"]), unit="%",  # type: ignore[arg-type]
                  group=str(artefact["segment"]), numerator_n=int(artefact["flagged"]),  # type: ignore[call-overload]
                  denominator_n=int(artefact["n"]), digits=1)  # type: ignore[call-overload]
        factory.add(
            "method_artefact", ["vigilance"],
            f"In segment {artefact['segment']}, the detector `{artefact['detector']}` flags "
            f"{_pct(100 * float(artefact['share']))} of the units. Such a share is a property "  # type: ignore[arg-type]
            "of the method on this segment, not a set of atypical cases.",
            f"Dans le segment {artefact['segment']}, le détecteur `{artefact['detector']}` "
            f"signale {_pct(100 * float(artefact['share']))} des unités. Une telle part relève "  # type: ignore[arg-type]
            "de la méthode sur ce segment, non d'un ensemble de cas atypiques.",
            stats, descriptive_filters(n=int(artefact["n"]), min_cell=min_cell),  # type: ignore[call-overload]
            subject={"structure": "anomalies", "segment": artefact["segment"],
                     "detector": artefact["detector"]},
            reason="method artefact: implausible share flagged by one detector", quotes=[flagged])

    extra_anomalies: dict[str, dict[str, int]] = {}
    for extra_name, extra in spec.anomalies.extra_spaces.items():
        extra_x = spaces[extra_name]
        found, _ = an.detect(extra_x.to_numpy(), spec.anomalies, seed,
                             lof_neighbors=extra.lof_neighbors)
        concordant = (found.sum(axis=1) >= spec.anomalies.concordance).to_numpy()
        extra_anomalies[extra_name] = {"n": len(extra_x), "concordant": int(concordant.sum()),
                                       **{d: int(found[d].sum()) for d in an.DETECTORS}}
        flags[f"concordant_{extra_name}"] = pd.Series(concordant.astype(int), index=extra_x.index)

    stats = factory.stats()
    quoted = [stats.add("atypical_cases", total, numerator_n=total, denominator_n=n, digits=0)]
    stats.add("atypical_share", 100 * total / n, unit="%", numerator_n=total, denominator_n=n,
              digits=1)
    for rate, value in band.items():
        quoted.append(stats.add("atypical_cases_at_rate", value, group=f"contamination={rate:g}",
                                numerator_n=value, denominator_n=n, digits=0))
    for row in by_segment.itertuples():
        stats.add("atypical_cases", row.concordant, group=str(row.segment),
                  numerator_n=int(row.concordant), denominator_n=int(row.n), digits=0)
    for name_extra, numbers in extra_anomalies.items():
        stats.add("atypical_cases", numbers["concordant"], group=f"space={name_extra}",
                  numerator_n=numbers["concordant"], denominator_n=numbers["n"], digits=0)
    for row in anomaly_profile.itertuples():
        stats.add(f"{row.variable}:{row.statistic}",
                  100 * row.value if row.statistic == "rate" else row.value,
                  unit="%" if row.statistic == "rate" else "", group=str(row.group),
                  numerator_n=int(row.numerator_n), denominator_n=int(row.n), digits=1)
    low_band, high_band = min(band.values()), max(band.values())
    factory.add(
        "anomaly_profile", ["vigilance"],
        f"{total} units ({_pct(100 * total / n)}) are flagged by at least "
        f"{spec.anomalies.concordance} of 3 detectors inside their segment; the count goes from "
        f"{low_band} to {high_band} when the expected rate varies. They are attention points "
        "for case-by-case expert review. Being atypical is neither a fault nor a failure.",
        f"{total} unités ({_pct(100 * total / n)}) sont signalées par au moins "
        f"{spec.anomalies.concordance} détecteurs sur 3 au sein de leur segment ; ce nombre va "
        f"de {low_band} à {high_band} quand le taux attendu varie. Ce sont des points "
        "d'attention pour un examen expert au cas par cas. Être atypique n'est ni une faute "
        "ni un échec.",
        stats, descriptive_filters(
            n=total, min_cell=min_cell, robust=total >= min_cell,
            robustness_evidence=[f"two-of-three concordance; sensitivity band {low_band} to "
                                 f"{high_band}"]),
        subject={"structure": "anomalies", "space": space_name,
                 "detectors": list(an.DETECTORS)},
        limits=["L-no-counterfactual", "L-expert-pending"],
        questions=["Which of the traits of the atypical profile call for a file review?"],
        quotes=quoted)

    # ---------------------------------------------------------------- dynamics
    composition = describe.cohort_composition(table, segments, pack)
    stock_flow = pd.DataFrame()
    survival = describe.survival_by_cohort(table, pack)
    if len(composition) and structure_ok:
        stock_flow = describe.stock_and_flow(composition, segments)
        stats = factory.stats()
        by_cell: dict[tuple[str, int], Statistic] = {}
        for row in composition.itertuples():
            by_cell[(str(row.segment), int(row.cohort))] = stats.add(
                "share_of_cohort", row.share_pct, unit="%",
                group=f"{row.segment}|{int(row.cohort)}" + ("|partial" if row.partial else ""),
                numerator_n=int(row.n), denominator_n=int(row.cohort_n), digits=1)
        by_stock: dict[str, Statistic] = {}
        for row in stock_flow.itertuples():
            by_stock[str(row.segment)] = stats.add(
                "share_of_stock", row.stock_share_pct, unit="%", group=str(row.segment),
                numerator_n=int(row.stock_n), denominator_n=n, digits=1)
        moved = stock_flow.assign(change=stock_flow["last_share_pct"] - stock_flow["first_share_pct"])
        top = moved.loc[moved["change"].abs().idxmax()]
        quoted = [by_stock[str(top["segment"])]] + [
            by_cell[key] for key in ((str(top["segment"]), int(top["first_cohort"])),
                                     (str(top["segment"]), int(top["last_cohort"]))) if key in by_cell]
        factory.add(
            "cohort_dynamic", ["steering"],
            f"The make-up of entry cohorts changes: segment {top['segment']} goes from "
            f"{_pct(top['first_share_pct'])} of the {int(top['first_cohort'])} cohort to "
            f"{_pct(top['last_share_pct'])} of the {int(top['last_cohort'])} cohort, for "
            f"{_pct(top['stock_share_pct'])} of the whole population. The stock hides what the "
            "flow shows.",
            f"La composition des cohortes d'entrée évolue : le segment {top['segment']} passe de "
            f"{_pct(top['first_share_pct'])} de la cohorte {int(top['first_cohort'])} à "
            f"{_pct(top['last_share_pct'])} de la cohorte {int(top['last_cohort'])}, pour "
            f"{_pct(top['stock_share_pct'])} de l'ensemble. Le stock masque ce que montre le flux.",
            stats, descriptive_filters(
                n=n, min_cell=min_cell,
                robustness_evidence=["the cohort is a variable of the segmentation space; "
                                     "see the cohort diagnostic"] if diagnostic else None),
            subject={"structure": "dynamics", "partial_cohorts": pack.cohort.partial  # type: ignore[union-attr]
                     },
            robustness={"cohort_diagnostic": diagnostic},
            limits=["L-partial-cohort", "L-cohort-in-space"],
            questions=["Does this shift match a change in the applicants or in the selection?"],
            quotes=quoted)
    if len(survival) and survival["at_term"].any():
        stats = factory.stats()
        quoted = [stats.add("signal_rate", row.rate_pct, unit="%", group=f"cohort={int(row.cohort)}",
                            numerator_n=int(row.signal_n), denominator_n=int(row.n), digits=1)
                  for row in survival[survival["at_term"]].itertuples()]
        first_row = survival[survival["at_term"]].iloc[0]
        factory.add(
            "survival_signal", ["steering", "accountability"],
            f"`{spec.survival_signal}`: {_pct(first_row['rate_pct'])} of the "
            f"{int(first_row['cohort'])} cohort, the only kind of cohort that has reached its "
            "term. A missing signal is not an exit: it may be a record that was not linked.",
            f"`{spec.survival_signal}` : {_pct(first_row['rate_pct'])} de la cohorte "
            f"{int(first_row['cohort'])}, seules les cohortes arrivées à terme étant lisibles. "
            "Une absence de signal n'est pas une sortie : il peut s'agir d'un dossier non apparié.",
            stats, descriptive_filters(n=int(first_row["n"]), min_cell=min_cell),
            subject={"structure": "dynamics", "variable": spec.survival_signal},
            limits=["L-linkage-incomplete"], quotes=quoted[:1])

    # ------------------------------------------------------ selection contrast
    contrasts: dict[str, pd.DataFrame] = {}
    for other_name, other_space in pack.spaces.items():
        if other_name == space_name or other_space.filter is None or not structure_ok:
            continue
        contrast = describe.selection_contrast(segments, spaces[other_name].index)
        contrasts[other_name] = contrast
        stats = factory.stats()
        for row in contrast.itertuples():
            stats.add("coverage", row.coverage_pct, unit="%", group=str(row.segment),
                      numerator_n=int(row.inside_n), denominator_n=int(row.n), digits=1)
        inside = len(spaces[other_name])
        shown_rows = [(s.value, s.group) for s in stats.items if s.value is not None]
        covered = stats.add("coverage", 100 * inside / n, unit="%", group="all",
                            numerator_n=inside, denominator_n=n, digits=1)
        ends = (_pct(min(shown_rows)[0]), min(shown_rows)[1], _pct(max(shown_rows)[0]), max(shown_rows)[1]) \
            if len(shown_rows) >= 2 else None
        en = ": from {} ({}) to {} ({})".format(*ends) if ends else ""
        fr = " : de {} ({}) à {} ({})".format(*ends) if ends else ""
        factory.add(
            "selection_contrast", ["accountability"],
            f"The space `{other_name}` covers {inside} of {n} units ({_pct(100 * inside / n)}). "
            f"Its coverage differs by segment{en}. What is "
            "observed there describes these units, not the population.",
            f"L'espace `{other_name}` couvre {inside} unités sur {n} ({_pct(100 * inside / n)}). "
            f"Sa couverture diffère selon les segments{fr}. Ce qui "
            "y est observé décrit ces unités, non la population.",
            stats, descriptive_filters(n=inside, min_cell=min_cell),
            subject={"structure": "selection", "space": other_name},
            limits=["L-selection"], quotes=[covered])

    # ------------------------------------------------------------------- text
    model = None
    trends = pd.DataFrame()
    nomenclature = pd.DataFrame()
    if corpus is not None and pack.corpus is not None and len(corpus) > spec.topics.min_df:
        stopwords: list[str] = []
        if spec.topics.stopwords:
            stopwords = pack.resolve(spec.topics.stopwords).read_text(encoding="utf-8").split()
        cohort_column = pack.cohort.variable if pack.cohort else None
        model = topics.topic_model(corpus, pack.corpus.text, cohort_column, spec.topics, stopwords,
                                   seed, legacy=legacy)
        log("text", "topic_model", "language detected, topic model fitted", **model.counts)
        partial = pack.cohort.partial if pack.cohort else []
        trends = topics.topic_trends(model.by_cohort, partial)
        if spec.topics.official_nomenclature:
            nomenclature = topics.nomenclature_comparison(
                model.documents, corpus[spec.topics.official_nomenclature])
        top_terms = {int(t): part.sort_values("rank")["term"].tolist()
                     for t, part in model.terms.groupby("topic")}
        stats = factory.stats()
        stats.add("documents_in_shares", model.counts["in_shares"],
                  numerator_n=model.counts["in_shares"], denominator_n=model.counts["documents"],
                  digits=0)
        stats.add("vocabulary_terms", model.counts["vocabulary"])
        for row in model.shares.itertuples():
            stats.add("topic_share", row.share_pct, unit="%", group=f"T{row.topic}",
                      numerator_n=int(row.n), denominator_n=model.counts["in_shares"], digits=1)
        for row in nomenclature.itertuples():
            stats.add("top_official_category_share", row.top_category_share_pct, unit="%",
                      group=f"T{row.topic}|{row.top_category}", numerator_n=int(row.top_category_n),
                      denominator_n=int(row.n), digits=1)
        factory.add(
            "topic", ["steering"],
            f"The descriptions fall into {spec.topics.n_topics} topics "
            f"({model.counts['in_shares']} documents, {model.counts['vocabulary']} terms). "
            "Topics are read from their most frequent terms and need a name from a reviewer.",
            f"Les descriptions se répartissent en {spec.topics.n_topics} thèmes "
            f"({model.counts['in_shares']} documents, {model.counts['vocabulary']} termes). "
            "Les thèmes se lisent à partir de leurs termes les plus fréquents et doivent être "
            "nommés par un relecteur.",
            stats, descriptive_filters(n=model.counts["in_shares"], min_cell=min_cell),
            subject={"structure": "topics", "top_terms": top_terms,
                     "language": "all" if legacy else spec.topics.language},
            limits=["L-topic-model", "L-expert-pending"],
            questions=["What name would you give to each topic?",
                       "Which topics does the official nomenclature fail to capture?"])
        for row in trends[trends["steady"]].itertuples() if len(trends) else []:
            stats = factory.stats()
            quoted = [
                stats.add("topic_share", row.first_share_pct, unit="%",
                          group=f"T{row.topic}|{int(row.first_cohort)}", numerator_n=int(row.first_n),
                          denominator_n=int(row.first_cohort_n), digits=1),
                stats.add("topic_share", row.last_share_pct, unit="%",
                          group=f"T{row.topic}|{int(row.last_cohort)}", numerator_n=int(row.last_n),
                          denominator_n=int(row.last_cohort_n), digits=1)]
            direction = ("rises", "progresse") if row.change_points > 0 else ("falls", "recule")
            factory.add(
                "topic_trend", ["steering"],
                f"Topic T{row.topic} ({', '.join(top_terms[row.topic][:5])}) {direction[0]} from "
                f"{_pct(row.first_share_pct)} of the {int(row.first_cohort)} cohort to "
                f"{_pct(row.last_share_pct)} of the {int(row.last_cohort)} cohort.",
                f"Le thème T{row.topic} ({', '.join(top_terms[row.topic][:5])}) {direction[1]} de "
                f"{_pct(row.first_share_pct)} de la cohorte {int(row.first_cohort)} à "
                f"{_pct(row.last_share_pct)} de la cohorte {int(row.last_cohort)}.",
                stats, descriptive_filters(
                    n=int(row.last_cohort_n), min_cell=min_cell, robust=True,
                    robustness_evidence=[f"rank correlation with cohort {row.rank_correlation:.2f} "
                                         "over complete cohorts"]),
                subject={"structure": "topics", "topic": int(row.topic)},
                limits=["L-topic-model", "L-partial-cohort"], quotes=quoted)
        documents_n = model.counts["documents"]
        # Reported only when it is true: more than one language, or documents left out.
        if sum(count > 0 for count in model.languages.values()) > 1 \
                or model.counts["modelled"] < documents_n:
            stats = factory.stats()
            modelled = stats.add("modelled_documents", 100 * model.counts["modelled"] / documents_n,
                                 unit="%", numerator_n=model.counts["modelled"],
                                 denominator_n=documents_n, digits=1)
            for language, count in model.languages.items():
                stats.add("documents", 100 * count / documents_n, unit="%", group=language,
                          numerator_n=count, denominator_n=documents_n, digits=1)
            factory.add(
                "language_mix", ["accountability"],
                f"The {documents_n} descriptions are written in several languages; the topic model "
                f"covers {model.counts['modelled']} of them.",
                f"Les {documents_n} descriptions sont rédigées en plusieurs langues ; le modèle de "
                f"thèmes en couvre {model.counts['modelled']}.",
                stats, descriptive_filters(n=documents_n, min_cell=min_cell),
                subject={"structure": "topics"}, limits=["L-topic-model"], quotes=[modelled])

    # ------------------------------------------------------------- limits register
    limits = [
        {"id": "L-no-counterfactual", "family": "method",
         "limit": "No comparison group: nothing here measures an effect of the policy.",
         "limit_fr": "Pas de groupe de comparaison : rien ici ne mesure un effet de la politique.",
         "raised_by": "always"},
        {"id": "L-expert-pending", "family": "method",
         "limit": "Expert review has not taken place: every result is a candidate.",
         "limit_fr": "L'examen expert n'a pas eu lieu : chaque résultat est un candidat.",
         "raised_by": "validation"},
        {"id": "L-overlap", "family": "method",
         "limit": f"Segments overlap (mean silhouette {seg.silhouette:.3f}); membership of "
                  "borderline units is uncertain.", "raised_by": "segmentation",
         "limit_fr": f"Les segments se chevauchent (silhouette moyenne {seg.silhouette:.3f}) ; "
                     "l'appartenance des unités frontalières est incertaine."},
    ]
    if pack.cohort and pack.cohort.partial:
        limits.append({"id": "L-partial-cohort", "family": "data",
                       "limit": "The last cohort is partial and is not compared with full years.",
                       "limit_fr": "La dernière cohorte est partielle et n'est pas comparée aux "
                                   "années complètes.",
                       "raised_by": "dynamics"})
    if diagnostic:
        limits.append({"id": "L-cohort-in-space", "family": "method",
                       "limit": "The cohort is a variable of the segmentation space; without it "
                                "the partition agrees with the retained one at ARI "
                                f"{diagnostic['ari_with_retained_partition']:.3f}.",
                       "limit_fr": "La cohorte est une variable de l'espace de segmentation ; sans "
                                   "elle, la partition concorde avec celle retenue à un ARI de "
                                   f"{diagnostic['ari_with_retained_partition']:.3f}.",
                       "raised_by": "segmentation"})
    if unexamined:
        limits.append({"id": "L-anomaly-small-segment", "family": "method",
                       "limit": f"Atypical cases were not searched in {len(unexamined)} segment(s) "
                                "with too few units for the detectors.",
                       "limit_fr": f"Les cas atypiques n'ont pas été recherchés dans {len(unexamined)} "
                                   "segment(s) trop petit(s) pour les détecteurs.",
                       "raised_by": "anomalies"})
    if contrasts:
        limits.append({"id": "L-selection", "family": "data",
                       "limit": "Enriched sub-populations are not random samples of the population.",
                       "limit_fr": "Les sous-populations enrichies ne sont pas des échantillons "
                                   "aléatoires de la population.",
                       "raised_by": "selection"})
    if len(survival):
        limits.append({"id": "L-linkage-incomplete", "family": "data",
                       "limit": "Signals obtained by record linkage undercount: an unlinked "
                                "record looks like an absence.", "raised_by": "linkage",
                       "limit_fr": "Les signaux obtenus par appariement sous-estiment : un dossier "
                                   "non apparié ressemble à une absence."})
    if model is not None:
        limits.append({"id": "L-topic-model", "family": "method",
                       "limit": "Topics depend on the vocabulary thresholds and on the language "
                                "handled; short texts carry little signal.", "raised_by": "text",
                       "limit_fr": "Les thèmes dépendent des seuils de vocabulaire et de la langue "
                                   "traitée ; les textes courts portent peu de signal."})

    # ----------------------------------------------------------------- writing
    store, results = run_dir / "store", run_dir / "results"
    unit = pd.DataFrame({"segment": segments, "kmeans": seg.kmeans, "ward": seg.ward,
                         "gmm": seg.gmm, "gmm_probability": seg.gmm_probability,
                         "borderline": borderline.astype(int)}, index=x.index)
    unit.join(flags).to_csv(store / "segments.csv")
    project(x, spec.projection, seed, with_umap=with_umap).to_csv(store / "projection.csv")
    # Ten significant digits: sums over threads differ in the last bits from one run to the next.
    k_table.to_csv(results / "k_selection.csv", index=False, float_format="%.10g")
    stabilities.to_csv(results / "stability.csv", index=False)
    pd.DataFrame(seg.triangulation).to_csv(results / "triangulation.csv", index=False)
    profiles.to_csv(results / "segment_profiles.csv", index=False)
    by_segment.to_csv(results / "anomalies_by_segment.csv", index=False)
    anomaly_profile.to_csv(results / "anomaly_profile.csv", index=False)
    if len(composition):
        composition.to_csv(results / "cohort_composition.csv", index=False)
        stock_flow.to_csv(results / "stock_and_flow.csv", index=False)
    if len(survival):
        survival.to_csv(results / "survival_by_cohort.csv", index=False)
    for other_name, contrast in contrasts.items():
        contrast.to_csv(results / f"selection_contrast_{other_name}.csv", index=False)
    if model is not None:
        model.documents.to_csv(store / "document_topics.csv", index=False)
        model.terms.to_csv(results / "topic_terms.csv", index=False)
        model.by_cohort.to_csv(results / "topics_by_cohort.csv", index=False)
        trends.to_csv(results / "topic_trends.csv", index=False)
        nomenclature.to_csv(results / "topic_nomenclature.csv", index=False)
    payload = {"schema_version": 1, "run_id": run_id, "study_id": pack.id,
               "findings": [f.model_dump() for f in factory.findings], "limits": limits}
    (run_dir / "findings.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    log("findings", "write", "findings written with their filters",
        findings=len(factory.findings),
        candidates=sum(f.status == "candidate" for f in factory.findings),
        rejected=sum(f.status == "rejected" for f in factory.findings),
        artefacts=sum(f.status == "artefact" for f in factory.findings))
    journal.write(run_dir, name="analysis_journal", audit=False)

    by_status: dict[str, int] = {}
    for finding in factory.findings:
        by_status[finding.status] = by_status.get(finding.status, 0) + 1
    summary = {
        "run_id": run_id, "mode": mode, "units": n, "space": space_name, "k": k,
        "silhouette": round(seg.silhouette, 3),
        "stability": {int(s["k"]): [round(s["ari_mean"], 3), round(s["ari_sd"], 3)] for s in stab},
        "segment_sizes": sorted((int(v) for v in sizes), reverse=True),
        "atypical_cases": total, "sensitivity": {f"{r:g}": v for r, v in band.items()},
        "extra_spaces": {name: v["concordant"] for name, v in extra_anomalies.items()},
        "topics": model.counts if model is not None else None,
        "findings": by_status, "limits": len(limits),
    }
    return AnalysisResult(run_id, mode, k, k_table, stabilities, seg, segments, profiles,
                          by_segment, flags, band, extra_anomalies, anomaly_profile, composition,
                          model, factory.findings, limits, summary)
