"""Replication mode against the four analysis scripts of the thesis, on synthetic data."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from polisight.analysis.pipeline import AnalysisResult
from polisight.synth.dz_startup_label import SyntheticStudy
from tests.conftest import Run
from tests.oracle import run_original_analysis, run_original_pipeline

pytestmark = pytest.mark.oracle

# Names that the thesis scripts give to raw k-means labels (docs/SPEC.md, quirk A3).
SCRIPT_NAMES = {1: "S1", 4: "S2", 0: "S3", 3: "S4", 2: "S5"}


@pytest.fixture(scope="module")
def original(synthetic: SyntheticStudy,
             tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, str]]:
    work = tmp_path_factory.mktemp("original-analysis")
    outputs = run_original_pipeline(synthetic.out_dir, work)
    return outputs, run_original_analysis(outputs, work)


def test_k_selection_identical(original: tuple[Path, dict[str, str]],
                               replication_analysis: AnalysisResult) -> None:
    expected = pd.read_csv(original[0] / "ch6_selection_k.csv")
    obtained = replication_analysis.k_table
    assert expected["k"].tolist() == obtained["k"].tolist()
    for theirs, ours in (("inertie", "inertia"), ("silhouette", "silhouette"),
                         ("davies_bouldin", "davies_bouldin"), ("calinski", "calinski_harabasz")):
        np.testing.assert_allclose(obtained[ours], expected[theirs], rtol=1e-12)


def test_stability_identical(original: tuple[Path, dict[str, str]],
                             replication_analysis: AnalysisResult) -> None:
    printed = original[1]["ch6_segmentation.py"]
    found = {int(k): (float(m), float(s)) for k, m, s in re.findall(
        r"stabilité k=(\d+): ARI bootstrap = ([\d.]+) ± ([\d.]+)", printed)}
    assert set(found) == {3, 4, 5, 6}
    for row in replication_analysis.stabilities.itertuples():
        assert (round(row.ari_mean, 3), round(row.ari_sd, 3)) == found[int(row.k)]


def test_labels_of_three_methods_identical(original: tuple[Path, dict[str, str]],
                                           replication_run: Run,
                                           replication_analysis: AnalysisResult) -> None:
    expected = pd.read_csv(original[0] / "ch6_labels_3methodes.csv", index_col=0)
    obtained = pd.read_csv(replication_run.out / "store" / "segments.csv", index_col=0)
    assert list(expected.index) == list(obtained.index)
    assert (expected["labels_km"] == obtained["kmeans"]).all()
    assert (expected["labels_cah"] == obtained["ward"]).all()
    assert (expected["labels_gmm_diag"] == obtained["gmm"]).all()
    printed = original[1]["ch6_profils.py"]
    aris = re.search(r"ARI km-cah: ([\d.]+) \| km-gmm\(diag\): ([\d.]+) \| cah-gmm\(diag\): ([\d.]+)",
                     printed)
    assert aris is not None
    ours = [round(float(t["ari"]), 3) for t in replication_analysis.segmentation.triangulation]
    assert ours == [float(v) for v in aris.groups()]
    pca = re.search(r"ACP : \d+ composantes pour 70 %, (\d+) pour 80 %", printed)
    ari_pca = re.search(r"ARI espace complet vs ACP: ([\d.]+)", printed)
    assert pca is not None and ari_pca is not None
    assert replication_analysis.segmentation.pca["components"] == int(pca.group(1))
    assert round(float(replication_analysis.segmentation.pca["ari_with_full_space"]), 3) == float(  # type: ignore[arg-type]
        ari_pca.group(1))


def test_profiles_identical(original: tuple[Path, dict[str, str]], replication_run: Run,
                            replication_analysis: AnalysisResult) -> None:
    expected = pd.read_csv(original[0] / "ch6_profils_segments.csv").set_index("segment")
    units = pd.read_csv(replication_run.out / "store" / "segments.csv", index_col=0)
    name_of = units.groupby("kmeans")["segment"].first().to_dict()
    profiles = replication_analysis.profiles.set_index(["segment", "variable", "category"])["value"]
    checks = {"age_label_med": ("age_au_label", ""), "employes_med": ("employes", ""),
              "avancement_med": ("avancement_ord", ""), "forme_med": ("forme_ord", ""),
              "cohorte_med": ("cohorte", ""), "part_alger_%": ("implantation_alger", "1"),
              "part_femmes_%": ("genre", "femme"), "benef_asf_%": ("benef_asf", "1"),
              "renouvellement_%": ("renouvellement", "1"), "present_fin_%": ("present_base_fin", "1")}
    for raw, row in expected.iterrows():
        name = name_of[raw]
        assert int(row["effectif"]) == int((units["kmeans"] == raw).sum())
        for theirs, (variable, category) in checks.items():
            ours = profiles[(name, variable, category)]
            assert round(float(ours), 1) == pytest.approx(row[theirs]), (theirs, raw)


def test_anomalies_identical(original: tuple[Path, dict[str, str]], replication_run: Run,
                             replication_analysis: AnalysisResult) -> None:
    expected = pd.read_csv(original[0] / "ch6_anomalies_espace1.csv", index_col=0)
    obtained = pd.read_csv(replication_run.out / "store" / "segments.csv", index_col=0)
    for theirs, ours in (("dbscan", "dbscan"), ("iforest", "iforest"), ("lof", "lof"),
                         ("anomalie_concordante", "concordant")):
        assert (expected[theirs] == obtained[ours]).all(), theirs
    by_segment = pd.read_csv(original[0] / "ch6_anomalies_par_segment.csv").set_index("segment")
    name_of = {SCRIPT_NAMES[raw]: ours for raw, ours in
               obtained.groupby("kmeans")["segment"].first().items()}
    ours_rows = replication_analysis.anomalies_by_segment.set_index("segment")
    for theirs_name, row in by_segment.iterrows():
        mine = ours_rows.loc[name_of[theirs_name]]
        assert round(float(mine["eps"]), 2) == row["eps"]
        assert int(mine["concordant"]) == int(row["concordantes_2sur3"])
    printed = original[1]["ch6_anomalies.py"]
    band = {float(c): int(v) for c, v in re.findall(
        r"contamination=([\d.]+): (\d+) anomalies concordantes", printed)}
    assert band == replication_analysis.sensitivity
    space2 = pd.read_csv(original[0] / "ch6_anomalies_espace2.csv", index_col=0)["anomalie_esp2"]
    assert int(space2.sum()) == replication_analysis.extra_anomalies["documented"]["concordant"]
    assert (space2.astype(int) == obtained.loc[space2.index, "concordant_documented"]).all()


def test_topics_identical(original: tuple[Path, dict[str, str]], replication_run: Run,
                          replication_analysis: AnalysisResult) -> None:
    model = replication_analysis.topic_model
    assert model is not None
    expected = pd.read_csv(original[0] / "ch6_lda_termes.csv")
    for row in expected.itertuples():
        topic = int(row.theme[1:])
        ours = model.terms[model.terms["topic"] == topic].sort_values("rank")["term"].tolist()
        assert ours == row.termes.split(", ")
    themes = pd.read_csv(original[0] / "ch6_lda_themes.csv")
    documents = pd.read_csv(replication_run.out / "store" / "document_topics.csv")
    assert themes["id_etude"].tolist() == documents["study_id"].tolist()
    assert themes["theme_dominant"].tolist() == documents["topic"].tolist()
    printed = original[1]["ch6_tendances.py"]
    size = re.search(r"LDA : vocabulaire = (\d+) termes, (\d+) documents", printed)
    assert size is not None
    assert (model.counts["vocabulary"], model.counts["modelled"]) == (int(size.group(1)),
                                                                     int(size.group(2)))


def test_cohort_composition_identical(original: tuple[Path, dict[str, str]], replication_run: Run,
                                      replication_analysis: AnalysisResult) -> None:
    study = pd.read_csv(original[0] / "base_etude_enrichie_pseudonymisee.csv").set_index("id_etude")
    labels = pd.read_csv(original[0] / "ch6_segments_kmeans5.csv", index_col=0)["segment"]
    expected = pd.crosstab(study.loc[labels.index, "cohorte"], labels, normalize="index") * 100
    units = pd.read_csv(replication_run.out / "store" / "segments.csv", index_col=0)
    name_of = units.groupby("kmeans")["segment"].first().to_dict()
    for row in replication_analysis.composition.itertuples():
        raw = next(r for r, name in name_of.items() if name == row.segment)
        assert row.share_pct == pytest.approx(expected.loc[row.cohort, raw])
