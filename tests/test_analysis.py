"""Analysis and findings (SPEC rows PR-3 to PR-7, AN-1 to AN-18, DP-16)."""

from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd
import pytest
from sklearn.datasets import make_blobs
from sklearn.metrics import adjusted_rand_score

from polisight.analysis import anomalies as an
from polisight.analysis import describe, topics
from polisight.analysis.pipeline import AnalysisError, AnalysisResult, analyse
from polisight.analysis.segmentation import (
    borderline_units,
    canonical_names,
    choose_k,
    k_selection_table,
    matched_diagonal,
    segment,
    stability,
)
from polisight.core.pack import AnomalySpec, Pack, SegmentationSpec, TopicSpec
from polisight.findings.model import FilterResult, Filters, StatisticBuilder, resolve_status
from polisight.prep.privacy import Vault
from polisight.synth.dz_startup_label import SyntheticStudy
from polisight.validation.filters import segmentation_filters
from tests.conftest import Run

FAST = SegmentationSpec(n_init=5, stability_resamples=8, stability_n_init=3, gmm_n_init=2,
                        k_range=(2, 6))


@pytest.fixture(scope="module")
def blobs() -> np.ndarray:
    x, _ = make_blobs(n_samples=400, centers=4, n_features=6, cluster_std=0.6, random_state=1)
    return x


# ------------------------------------------------------------------ segmentation


def test_k_selection_table(blobs: np.ndarray) -> None:
    table = k_selection_table(blobs, FAST, seed=42)
    assert table["k"].tolist() == [2, 3, 4, 5, 6]
    assert {"inertia", "silhouette", "davies_bouldin", "calinski_harabasz"} <= set(table.columns)
    assert table["inertia"].is_monotonic_decreasing
    assert table.loc[table["silhouette"].idxmax(), "k"] == 4


def test_bootstrap_stability_recovers_planted_k(blobs: np.ndarray) -> None:
    results = [stability(blobs, k, FAST, seed=42) for k in (3, 4, 5, 6)]
    table = k_selection_table(blobs, FAST, seed=42).set_index("k")["silhouette"].to_dict()
    assert choose_k(results, table) == 4  # k = 3 is as stable: the silhouette breaks the tie
    assert choose_k(results) == 3
    planted = next(r for r in results if r["k"] == 4)
    assert planted["ari_mean"] > 0.99 and planted["held_out_mean"] > 0.99
    assert all(r["resamples"] == 8 and r["fraction"] == 0.8 for r in results)


def test_triangulation_reports_all_pairs(blobs: np.ndarray) -> None:
    seg = segment(blobs, 4, FAST, seed=42)
    assert [t["pair"] for t in seg.triangulation] == ["kmeans-ward", "kmeans-gmm_diag",
                                                     "ward-gmm_diag"]
    for pair in seg.triangulation:
        assert pair["ari"] > 0.95 and pair["matched_one_to_one"] <= pair["matched_row_maxima"]  # type: ignore[operator]
    assert "converged" in seg.gmm_full
    assert matched_diagonal(np.array([0, 0, 1, 1]), np.array([1, 1, 0, 1])) == (3, 3)


def test_pca_robustness(blobs: np.ndarray) -> None:
    seg = segment(blobs, 4, FAST, seed=42)
    assert 1 <= seg.pca["components"] <= blobs.shape[1]  # type: ignore[operator]
    assert seg.pca["ari_with_full_space"] > 0.95  # type: ignore[operator]


def test_canonical_names_do_not_depend_on_label_numbers(blobs: np.ndarray) -> None:
    labels = segment(blobs, 4, FAST, seed=42).kmeans
    shuffled = np.array([3, 0, 2, 1])[labels]
    first = pd.Series(labels).map(canonical_names(labels, blobs))
    second = pd.Series(shuffled).map(canonical_names(shuffled, blobs))
    assert first.equals(second)
    sizes = first.value_counts()
    assert sizes["S1"] >= sizes["S2"] >= sizes["S3"] >= sizes["S4"]


def test_borderline_units_flagged() -> None:
    x, _ = make_blobs(n_samples=300, centers=[[0, 0], [2.2, 0]], cluster_std=1.0, random_state=0)
    seg = segment(x, 2, FAST, seed=42)
    flagged = borderline_units(seg, threshold=0.8)
    assert 0 < flagged.sum() < len(x)
    # Flagged units sit nearer to the boundary between the two centres.
    assert np.abs(x[flagged, 0] - 1.1).mean() < np.abs(x[~flagged, 0] - 1.1).mean()


def test_subsampling_journaled() -> None:
    x, _ = make_blobs(n_samples=600, centers=3, n_features=4, random_state=2)
    spec = FAST.model_copy(update={"max_units_quadratic": 200})
    seg = segment(x, 3, spec, seed=42)
    assert any("subsample of 200 units" in note for note in seg.notes)
    assert len(seg.ward) == 600 and not seg.notes == []
    assert segment(x, 3, FAST, seed=42).notes == []


# --------------------------------------------------------------------- anomalies


@pytest.fixture(scope="module")
def planted() -> tuple[pd.DataFrame, pd.Series, np.ndarray]:
    rng = np.random.default_rng(5)
    a = rng.normal(0, 1, size=(200, 5))
    b = rng.normal(8, 3, size=(200, 5))  # a more dispersed segment
    outliers = rng.normal(0, 1, size=(6, 5)) + 9
    x = pd.DataFrame(np.vstack([a, outliers, b]))
    segments = pd.Series(["S1"] * 206 + ["S2"] * 200)
    truth = np.zeros(len(x), dtype=bool)
    truth[200:206] = True
    return x, segments, truth


def test_per_segment_eps(planted: tuple[pd.DataFrame, pd.Series, np.ndarray]) -> None:
    x, segments, _ = planted
    _, by_segment = an.detect_by_segment(x, segments, AnomalySpec(), seed=42)
    radius = by_segment.set_index("segment")["eps"]
    assert radius["S2"] > 1.5 * radius["S1"]  # each segment gets a radius at its own scale


def test_planted_anomalies_recovered(planted: tuple[pd.DataFrame, pd.Series, np.ndarray]) -> None:
    x, segments, truth = planted
    flags, _ = an.detect_by_segment(x, segments, AnomalySpec(), seed=42)
    assert flags.loc[truth, "concordant"].sum() >= 5


def test_concordance_rule(planted: tuple[pd.DataFrame, pd.Series, np.ndarray]) -> None:
    x, segments, _ = planted
    flags, by_segment = an.detect_by_segment(x, segments, AnomalySpec(), seed=42)
    votes = flags[list(an.DETECTORS)].sum(axis=1)
    assert ((votes >= 2) == (flags["concordant"] == 1)).all()
    assert by_segment["concordant"].sum() == flags["concordant"].sum()
    strict, _ = an.detect_by_segment(x, segments, AnomalySpec(concordance=3), seed=42)
    assert strict["concordant"].sum() <= flags["concordant"].sum()


def test_sensitivity_band(planted: tuple[pd.DataFrame, pd.Series, np.ndarray]) -> None:
    x, segments, _ = planted
    band = an.sensitivity_band(x, segments, AnomalySpec(), seed=42)
    assert list(band) == [0.03, 0.05, 0.08]
    assert band[0.03] <= band[0.05] <= band[0.08]


def test_detector_artefact_reported() -> None:
    by_segment = pd.DataFrame([{"segment": "S1", "n": 236, "eps": 1.4, "dbscan": 204,
                                "iforest": 12, "lof": 12, "concordant": 19},
                               {"segment": "S2", "n": 200, "eps": 2.0, "dbscan": 6,
                                "iforest": 10, "lof": 10, "concordant": 8}])
    found = an.artefacts(by_segment, AnomalySpec())
    assert [(a["segment"], a["detector"]) for a in found] == [("S1", "dbscan")]


def test_anomaly_profile_aggregate_only(product_analysis: AnalysisResult) -> None:
    profile = product_analysis.anomaly_profile
    assert set(profile["group"]) == {"atypical", "rest"}
    assert "study_id" not in profile.columns and len(profile) == 2 * profile["variable"].nunique()
    finding = next(f for f in product_analysis.findings if f.kind == "anomaly_profile")
    text = json.dumps(finding.model_dump())
    assert not re.search(r"SU\d{4}", text)
    for word in ("fraud", "suspect", "failure of", "défaillan"):
        assert word not in text.lower()
    assert "neither a fault nor a failure" in finding.statement["text"]["en"]


# ---------------------------------------------------------------------- dynamics


def test_cohort_composition(product_analysis: AnalysisResult) -> None:
    composition = product_analysis.composition
    totals = composition.groupby("cohort")["share_pct"].sum()
    assert np.allclose(totals, 100)
    assert (composition.groupby("cohort")["n"].sum() == composition.groupby("cohort")[
        "cohort_n"].first()).all()


def test_partial_cohort_marked(pack: Pack, product_analysis: AnalysisResult) -> None:
    composition = product_analysis.composition
    assert set(composition.loc[composition["partial"], "cohort"]) == {2026}
    finding = next(f for f in product_analysis.findings if f.kind == "cohort_dynamic")
    assert "2026" not in finding.statement["text"]["en"]  # stock against complete cohorts only
    assert any(s.group.endswith("|partial") for s in finding.statistics)
    assert "L-partial-cohort" in finding.limits


def test_survival_signal_by_cohort(pack: Pack, product_run: Run,
                                   product_analysis: AnalysisResult) -> None:
    survival = pd.read_csv(product_run.out / "results" / "survival_by_cohort.csv")
    assert survival.loc[survival["at_term"], "cohort"].tolist() == [2021]
    finding = next(f for f in product_analysis.findings if f.kind == "survival_signal")
    assert [s.group for s in finding.statistics] == ["cohort=2021"]


def test_selection_contrast_finding(product_analysis: AnalysisResult) -> None:
    finding = next(f for f in product_analysis.findings if f.kind == "selection_contrast")
    said = finding.statement
    french = said["text"]["fr"] if "text" in said else said["fr"]
    assert not re.search(r"\b(?:from|to)\b", french), french
    assert finding.subject["space"] == "documented"
    assert "accountability" in finding.functions and "L-selection" in finding.limits
    assert len(finding.statistics) == product_analysis.k + 1  # one per segment, and the whole


def test_profiles_on_original_variables(pack: Pack, product_analysis: AnalysisResult) -> None:
    profiles = product_analysis.profiles
    assert not profiles["variable"].str.endswith("_r").any()  # never the scaled columns
    assert set(profiles["segment"]) == {"all", *product_analysis.segments.unique()}
    sizes = profiles[profiles["segment"] != "all"].groupby("segment")["n"].first()
    assert sizes.sum() == len(product_analysis.segments)


# -------------------------------------------------------------------------- text


def test_language_detected_first() -> None:
    assert topics.detect_language("Une plateforme pour les clients et les services") == "fr"
    assert topics.detect_language("A platform for the management of digital services") == "en"
    assert topics.detect_language("منصة رقمية لتسيير خدمات المؤسسات") == "ar"
    assert topics.detect_language("12345 ---") == "und" and topics.detect_language(None) == "und"


def _corpus() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    themes = {"a": ["sante", "patients", "medecins", "diagnostic"],
              "b": ["agriculture", "irrigation", "capteurs", "recolte"]}
    rows = []
    for i in range(240):
        cohort = 2021 + i % 4
        theme = "b" if rng.random() < 0.15 + 0.2 * (cohort - 2021) else "a"
        words = " ".join(rng.choice(themes[theme], size=8))
        rows.append({"study_id": f"U{i:03d}", "cohorte": cohort, "official": "X" if theme == "a"
                     else rng.choice(["Y", "Z"]), "text": f"Une solution pour les {words} et le suivi"})
    rows += [{"study_id": f"E{i}", "cohorte": 2022, "official": "X",
              "text": "A platform for the management of services"} for i in range(12)]
    rows += [{"study_id": f"A{i}", "cohorte": 2022, "official": "X",
              "text": "منصة رقمية لتسيير خدمات"} for i in range(10)]
    return pd.DataFrame(rows)


def test_topics_by_cohort() -> None:
    spec = TopicSpec(n_topics=2, min_df=5, max_df=0.9, ngram_max=1)
    model = topics.topic_model(_corpus(), "text", "cohorte", spec, ["une", "pour", "les", "et", "le"],
                               seed=42, legacy=False)
    assert model.languages == {"ar": 10, "en": 12, "fr": 240}
    assert model.counts["modelled"] == 240  # other languages are counted, not modelled
    assert np.allclose(model.by_cohort.groupby("cohort")["share_pct"].sum(), 100)
    assert model.shares["n"].is_monotonic_decreasing  # topics numbered by decreasing share
    trends = topics.topic_trends(model.by_cohort, partial=[])
    rising = trends[trends["change_points"] > 0].iloc[0]
    assert rising["steady"] and rising["rank_correlation"] > 0.8
    terms = set(model.terms.loc[model.terms["topic"] == rising["topic"], "term"].head(4))
    assert terms == {"agriculture", "irrigation", "capteurs", "recolte"}


def test_documents_without_vocabulary_are_left_out() -> None:
    corpus = _corpus()
    corpus.loc[:4, "text"] = "Une pour les et le"
    spec = TopicSpec(n_topics=2, min_df=5, max_df=0.9, ngram_max=1)
    stop = ["une", "pour", "les", "et", "le"]
    product = topics.topic_model(corpus, "text", "cohorte", spec, stop, seed=42, legacy=False)
    legacy = topics.topic_model(corpus, "text", "cohorte", spec, stop, seed=42, legacy=True)
    assert product.counts["without_vocabulary"] == 5
    assert product.counts["in_shares"] == product.counts["modelled"] - 5
    assert legacy.counts["in_shares"] == len(corpus)  # the thesis script keeps them (quirk T2)


def test_nomenclature_comparison() -> None:
    spec = TopicSpec(n_topics=2, min_df=5, max_df=0.9, ngram_max=1)
    corpus = _corpus()
    model = topics.topic_model(corpus, "text", "cohorte", spec, ["une", "pour", "les", "et", "le"],
                               seed=42, legacy=False)
    table = topics.nomenclature_comparison(model.documents, corpus["official"]).set_index("topic")
    assert table["top_category_share_pct"].max() > 95   # one topic sits in one official category
    assert table["top_category_share_pct"].min() < 75   # the other is spread: the list misses it
    assert (table["top_category_n"] <= table["n"]).all()


def test_product_topics_exclude_contact_details(product_analysis: AnalysisResult) -> None:
    model = product_analysis.topic_model
    assert model is not None
    assert not {"https", "www", "exemple", "synthetique", "dz"} & set(model.terms["term"])
    assert model.languages.get("ar", 0) > 0 and model.languages.get("en", 0) > 0
    assert model.counts["modelled"] == model.languages["fr"]


# ------------------------------------------------------- filters and findings


def _filters(**kw: object) -> Filters:
    base: dict[str, object] = dict(silhouette=0.12, smallest_segment=100, min_cell=5,
                                   stability_mean=0.99, stability_sd=0.004, min_stability=0.8,
                                   triangulation=[{"pair": "kmeans-ward", "ari": 0.54}],
                                   traits={"S1": ["x"], "S2": ["y"]})
    return segmentation_filters(**(base | kw))  # type: ignore[arg-type]


def test_four_filters_gate() -> None:
    filters = _filters()
    assert resolve_status("segment_structure", filters) == "candidate"  # expert review pending
    filters.expert = FilterResult(status="accepted", decided_by="reviewer-1")
    assert resolve_status("segment_structure", filters) == "validated"
    filters.expert = FilterResult(status="rejected", decided_by="reviewer-1")
    assert resolve_status("segment_structure", filters) == "rejected"
    failing = _filters(stability_mean=0.5)
    failing.expert = FilterResult(status="accepted", decided_by="reviewer-1")
    assert resolve_status("segment_structure", failing) == "rejected"  # acceptance cannot override
    assert resolve_status("method_artefact", filters) == "artefact"


def test_unstable_structure_not_reported() -> None:
    filters = _filters(stability_mean=0.62)
    assert filters.robustness.status == "fail"
    assert resolve_status("segment_structure", filters) == "rejected"


def test_interpretability_filter() -> None:
    filters = _filters(traits={"S1": ["x"], "S2": []})
    assert filters.interpretability.status == "fail"
    assert "S2" in filters.interpretability.evidence[0]
    assert resolve_status("segment_structure", filters) == "rejected"


def test_finding_requires_triangulation(product_analysis: AnalysisResult) -> None:
    structure = next(f for f in product_analysis.findings
                     if f.kind == "segment_structure" and f.status == "candidate")
    methods = {name for t in structure.robustness["triangulation"] for name in t["pair"].split("-")}
    assert {"kmeans", "ward", "gmm_diag"} <= methods
    assert structure.robustness["stability"]["resamples"] == 30
    assert "agreement between methods" in " ".join(structure.filters.robustness.evidence)


def test_rejected_structures_retained(product_run: Run, product_analysis: AnalysisResult) -> None:
    stored = json.loads((product_run.out / "findings.json").read_text(encoding="utf-8"))
    rejected = [f for f in stored["findings"] if f["status"] == "rejected"]
    assert len(rejected) == 3  # the three candidate k that were not retained
    assert all(f["reason"] and f["kind"] == "segment_structure" for f in rejected)
    ks = {f["subject"]["k"] for f in stored["findings"] if f["kind"] == "segment_structure"}
    assert ks == {3, 4, 5, 6}


def test_finding_has_function(product_analysis: AnalysisResult) -> None:
    allowed = {"allocation", "steering", "vigilance", "accountability"}
    kinds = {f.kind for f in product_analysis.findings}
    assert {"segment_structure", "segment_profile", "exposure_asymmetry", "anomaly_profile",
            "cohort_dynamic", "survival_signal", "selection_contrast", "topic",
            "language_mix"} <= kinds
    for finding in product_analysis.findings:
        assert finding.functions and set(finding.functions) <= allowed
        assert finding.statement["text"]["en"] and finding.statement["text"]["fr"]
        assert finding.filters.expert.status == "pending"
        assert finding.status != "validated"
        assert finding.provenance["seed"] == 42 and finding.provenance["data_hash"]


def test_method_artefact_supports_vigilance_only(product_analysis: AnalysisResult,
                                                 replication_analysis: AnalysisResult) -> None:
    for finding in product_analysis.findings + replication_analysis.findings:
        if finding.kind == "method_artefact":
            assert finding.functions == ["vigilance"] and finding.status == "artefact"


def test_no_cell_below_threshold_in_findings(pack: Pack, product_run: Run) -> None:
    stored = json.loads((product_run.out / "findings.json").read_text(encoding="utf-8"))
    suppressed = 0
    for finding in stored["findings"]:
        assert finding["disclosure"]["checked"] and finding["disclosure"]["min_cell"] >= 5
        for s in finding["statistics"]:
            if s["suppressed"]:
                suppressed += 1
                assert s["value"] is None and s["numerator_n"] is None
                assert s["id"] in finding["disclosure"]["suppressed"]
            else:
                assert s["numerator_n"] is None or s["numerator_n"] == 0 or s["numerator_n"] >= 5
                assert s["denominator_n"] is None or s["denominator_n"] >= 5
    assert suppressed > 0  # the synthetic data do contain small cells


def test_statistic_builder_suppression() -> None:
    builder = StatisticBuilder("F-0001", 5)
    assert builder.add("rate", 8.2, numerator_n=4, denominator_n=49).suppressed
    assert builder.add("rate", 95.0, numerator_n=46, denominator_n=49).suppressed  # complement of 3
    assert builder.add("rate", 0.0, numerator_n=0, denominator_n=49).value == 0.0
    assert builder.add("median", 3.0, numerator_n=3, denominator_n=3).denominator_n is None
    ok = builder.add("rate", 20.0, numerator_n=10, denominator_n=50)
    assert not ok.suppressed and ok.id == "F-0001.s5"
    assert builder.disclosure()["suppressed"] == ["F-0001.s1", "F-0001.s2", "F-0001.s4"]


def test_no_causal_wording_in_statements(product_analysis: AnalysisResult,
                                         replication_analysis: AnalysisResult) -> None:
    causal = re.compile(
        r"\b(causes?d?|leads? to|results? in|thanks to|due to|because of|impact of|"
        r"grâce à|à cause de|entraîne|provoque|permet de|a pour effet|conduit à)\b", re.IGNORECASE)
    for finding in product_analysis.findings + replication_analysis.findings:
        for text in finding.statement["text"].values():
            assert not causal.search(text), text


def test_projection_has_no_finding(product_run: Run, product_analysis: AnalysisResult) -> None:
    coordinates = pd.read_csv(product_run.out / "store" / "projection.csv", index_col=0)
    assert list(coordinates.columns) == ["pca_1", "pca_2"]
    assert len(coordinates) == len(product_analysis.segments)
    for finding in product_analysis.findings:
        assert "projection" not in finding.kind
        assert finding.subject.get("structure") != "projection"


def test_unit_level_results_stay_in_the_store(product_run: Run) -> None:
    identifier = re.compile(r"SU\d{4}")
    for path in (product_run.out / "results").glob("*.csv"):
        assert not identifier.search(path.read_text(encoding="utf-8")), path.name
    assert not identifier.search((product_run.out / "findings.json").read_text(encoding="utf-8"))
    assert identifier.search((product_run.out / "store" / "segments.csv").read_text())


def test_distinguishing_traits_screen(pack: Pack) -> None:
    table = pd.DataFrame({c: [0.0] * 40 for c in pack.representation.log1p_then_robust
                          + pack.representation.robust + pack.representation.binary})
    for c in pack.representation.one_hot:
        table[c] = "a"
    table.loc[:19, pack.representation.binary[0]] = 1
    segments = pd.Series(["S1"] * 20 + ["S2"] * 20)
    profiles = describe.segment_profiles(table, segments, pack)
    traits = describe.distinguishing_traits(profiles, table, pack)
    assert traits["S1"] == [pack.representation.binary[0]] == traits["S2"]


def test_analyse_needs_a_prepared_run(pack: Pack, tmp_path: object) -> None:
    with pytest.raises(AnalysisError):
        analyse(tmp_path, pack)  # type: ignore[arg-type]


# ------------------------------------------------ planted structure, end to end


def test_planted_structure_recovered(synthetic: SyntheticStudy, product_run: Run,
                                     product_analysis: AnalysisResult) -> None:
    """What the generator plants and the pipeline finds again, on 700 synthetic units.

    The five latent profiles overlap by construction (mean silhouette near 0.13, as in the
    thesis), so the segments are not expected to equal them: the test checks the contrasts
    that the encoded variables carry.
    """
    correspondence = Vault(product_run.vault, product_run.out / "store").read_table("correspondence")
    units = pd.read_csv(product_run.out / "store" / "segments.csv")
    table = synthetic.truth.merge(correspondence, left_on="name", right_on="denomination").merge(
        units, on="study_id")
    assert len(table) == len(units) == 700

    # The two profiles planted on opposite sides never share a segment.
    cross = pd.crosstab(table["profile"], table["segment"])
    assert ((cross.loc[0] > 0) & (cross.loc[2] > 0)).sum() == 0
    assert adjusted_rand_score(table["profile"], table["segment"]) > 0.1

    # Units that accumulate instruments are atypical far more often than the others.
    planted = table["accumulator"]
    assert table.loc[planted, "concordant"].mean() > 5 * table.loc[~planted, "concordant"].mean()

    # Extreme growth is visible only where accounts exist: the documented space finds it.
    assert (table.loc[table["extreme_growth"], "concordant_documented"] == 1).all()
    assert table["extreme_growth"].sum() >= 2

    # The topic planted to rise across cohorts is found as a steady rise.
    trends = pd.read_csv(product_run.out / "results" / "topic_trends.csv")
    rising = trends[trends["steady"] & (trends["change_points"] > 10)]
    assert len(rising) == 1 and rising["rank_correlation"].iloc[0] > 0.8
