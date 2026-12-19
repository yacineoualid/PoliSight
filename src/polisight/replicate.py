"""Replication table: published values against values obtained on the author's data.

Prints aggregates only. A count under the minimum cell is shown as "<5", and a
statistic that rests on such a count is shown as "withheld"; the comparison is
still made on the exact values, so PASS or FAIL remains meaningful.
"""

from __future__ import annotations

import csv
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml
from scipy.optimize import linear_sum_assignment

from polisight.analysis.pipeline import AnalysisResult, analyse
from polisight.core.pack import Pack
from polisight.prep.pipeline import PipelineError, PrepareResult, prepare


@dataclass
class Row:
    target: str
    published: Any
    obtained: Any
    status: str  # PASS, FAIL or INFO
    count: bool = True       # a count of units: small values are masked
    withheld: bool = False   # a statistic that rests on a small count: not displayed


def _row(target: str, published: Any, obtained: Any, *, count: bool = True,
         withheld: bool = False) -> Row:
    same = published == obtained
    if isinstance(published, float) or isinstance(obtained, float):
        same = (published is not None and obtained is not None
                and bool(np.isclose(float(published), float(obtained), rtol=0, atol=1e-9)))
    return Row(target, published, obtained, "PASS" if same else "FAIL", count, withheld)


def mask(value: Any, min_cell: int) -> str:
    """Text of a count for display: small non-zero counts are not shown."""
    if isinstance(value, int | float | np.integer) and not isinstance(value, bool) \
            and 0 < value < min_cell:
        return f"<{min_cell}"
    return "n/a" if value is None else str(value)


def _display(row: Row, value: Any, min_cell: int) -> str:
    if value is None:
        return "n/a"
    if row.withheld:
        return "withheld"
    return mask(value, min_cell) if row.count else str(value)


def _preparation_rows(pack: Pack, targets: dict[str, Any], result: PrepareResult) -> list[Row]:
    assert pack.replication is not None
    checkpoints = result.journal.checkpoints
    rows: list[Row] = []
    published_spaces = [targets["matrices"]["space1"], targets["matrices"]["space2"]]
    for (name, matrix), published in zip(result.spaces.items(), published_spaces, strict=False):
        rows.append(_row(f"space `{name}`: rows", published["rows"], int(matrix.shape[0])))
        rows.append(_row(f"space `{name}`: columns", published["cols"], int(matrix.shape[1])))
    rows.append(_row("cells set to the neutral value",
                     targets["matrices"]["neutralised_cells"]["value"],
                     result.summary["neutralised_cells"]))
    rows.append(_row("study table columns after whitelist",
                     targets["matrices"]["whitelist_columns"]["after"],
                     result.summary["study_table_columns"]))
    rows.append(_row("documents in the text corpus", targets["text"]["documents"]["value"],
                     result.summary["documents"]))
    if pack.replication.audit_file:
        with pack.resolve(pack.replication.audit_file).open(encoding="utf-8", newline="") as fh:
            published_audit = {(r["base"], r["point_de_controle"]): int(r["valeur"])
                               for r in csv.DictReader(fh)}
        for item in pack.replication.audit_map:
            rows.append(_row(f"audit: {item.base} / {item.point}",
                             published_audit.get((item.base, item.point)),
                             checkpoints.get(item.checkpoint)))
    # Cohort counts: the published ones sum to one unit less than the population
    # (docs/SPEC.md, D7 and Q9), so they are reported and not judged.
    if pack.cohort is not None and "population" in targets:
        found = result.study_table[pack.cohort.variable].value_counts()
        for year, published in targets["population"]["cohorts"].items():
            rows.append(Row(f"cohort {year}: units", published, int(found.get(year, 0)), "INFO"))
        rows.append(Row("units without a cohort", None,
                        int(result.study_table[pack.cohort.variable].isna().sum()), "INFO"))
    return rows


def _match_segments(published_sizes: dict[int, int], labels: np.ndarray) -> dict[int, int]:
    """Published segment (its label in the thesis run) -> label in this run, matched by size.

    Label numbers of k-means are arbitrary, so segments are never matched by number.
    """
    ours = np.bincount(labels)
    theirs = list(published_sizes)
    cost = np.array([[abs(published_sizes[t] - int(size)) for size in ours] for t in theirs])
    rows, cols = linear_sum_assignment(cost)
    return {theirs[r]: int(c) for r, c in zip(rows, cols, strict=True)}


def _analysis_rows(pack: Pack, targets: dict[str, Any], prepared: PrepareResult,
                   result: AnalysisResult) -> list[Row]:
    rep = pack.replication
    assert rep is not None and rep.package is not None
    package = pack.resolve(rep.package) / "aggregate_outputs"
    min_cell = pack.privacy.min_cell
    seg = result.segmentation
    rows: list[Row] = []

    # k selection table, at the precision the thesis script prints.
    published_k = pd.read_csv(package / "ch6_selection_k.csv").set_index("k")
    ours_k = result.k_table.set_index("k")
    for k in published_k.index:
        for theirs, ours, digits in (("inertie", "inertia", 0), ("silhouette", "silhouette", 3),
                                     ("davies_bouldin", "davies_bouldin", 2),
                                     ("calinski", "calinski_harabasz", 0)):
            rows.append(_row(f"k={k}: {ours}", round(float(published_k.loc[k, theirs]), digits),
                             round(float(ours_k.loc[k, ours]), digits) if k in ours_k.index else None,
                             count=False))
    stab = result.stabilities.set_index("k")
    for k, published in targets["bootstrap_stability"]["by_k"].items():
        for key, column in (("mean", "ari_mean"), ("sd", "ari_sd")):
            rows.append(_row(f"stability k={k}: ARI {key}", float(published[key]),
                             round(float(stab.loc[k, column]), 3) if k in stab.index else None,
                             count=False))

    # Segments, matched to the published ones by size.
    published_profiles = pd.read_csv(package / "ch6_profils_segments.csv").set_index("segment")
    match = _match_segments({int(s): int(n) for s, n in published_profiles["effectif"].items()},
                            seg.kmeans)
    thesis_name = {int(label): name for name, label in
                   targets["segments"]["thesis_kmeans_label"].items()}
    our_name = {raw: result.segments[seg.kmeans == raw].iloc[0] for raw in set(match.values())}
    profile = result.profiles.set_index(["segment", "variable", "category"])
    for label, row in published_profiles.iterrows():
        name, raw = thesis_name[int(label)], match[int(label)]
        mine = our_name[raw]
        rows.append(_row(f"{name}: units", int(row["effectif"]), int((seg.kmeans == raw).sum())))
        for column, ref in rep.profile_map.items():
            entry = profile.loc[(mine, ref.variable, ref.category)]
            digits = 2 if column == "completude_med" else 1
            rows.append(_row(f"{name}: {column}", float(row[column]),
                             round(float(entry["value"]), digits), count=False,
                             withheld=0 < int(entry["cell_n"]) < min_cell))
    silhouettes = [round(v, 3) for v in seg.silhouette_by_segment.values()]
    limits = targets["segments"]["silhouette_range"]
    rows.append(_row("silhouette by segment: lowest", limits["min"], min(silhouettes), count=False))
    rows.append(_row("silhouette by segment: highest", limits["max"], max(silhouettes), count=False))

    tri = {t["pair"]: t for t in seg.triangulation}
    published_tri = targets["triangulation"]
    rows.append(_row("ARI k-means / Ward", published_tri["ari_kmeans_ward"]["value"],
                     round(float(tri["kmeans-ward"]["ari"]), 3), count=False))  # type: ignore[arg-type]
    rows.append(_row("matched diagonal k-means / Ward (one-to-one)",
                     published_tri["matched_diagonal"]["value"],
                     tri["kmeans-ward"]["matched_one_to_one"]))
    rows.append(Row("matched diagonal k-means / Ward (row maxima)",
                    published_tri["matched_diagonal"]["value"],
                    tri["kmeans-ward"]["matched_row_maxima"], "INFO"))
    rows.append(_row("ARI k-means / mixture (diagonal)", published_tri["ari_kmeans_gmm_diag"]["value"],
                     round(float(tri["kmeans-gmm_diag"]["ari"]), 3), count=False))  # type: ignore[arg-type]
    rows.append(_row("ARI Ward / mixture (diagonal)", published_tri["ari_ward_gmm_diag"]["value"],
                     round(float(tri["ward-gmm_diag"]["ari"]), 3), count=False))  # type: ignore[arg-type]
    rows.append(_row("principal components for 80 % of variance",
                     published_tri["ari_full_vs_pca"]["components"], seg.pca["components"],
                     count=False))
    rows.append(_row("ARI full space / principal components",
                     published_tri["ari_full_vs_pca"]["value"],
                     round(float(seg.pca["ari_with_full_space"]), 3), count=False))  # type: ignore[arg-type]

    # Atypical cases.
    published_anomalies = targets["anomalies_space1"]
    by_segment = result.anomalies_by_segment.set_index("segment")
    label_of = {name: label for label, name in thesis_name.items()}
    for name, published in published_anomalies["by_segment"].items():
        mine = by_segment.loc[our_name[match[label_of[name]]]]
        rows.append(_row(f"{name}: DBSCAN radius", float(published["eps"]),
                         round(float(mine["eps"]), 2), count=False))
        for theirs, ours in (("dbscan", "dbscan"), ("iforest", "iforest"), ("lof", "lof"),
                             ("concordant", "concordant")):
            rows.append(_row(f"{name}: flagged by {ours}" if ours != "concordant"
                             else f"{name}: atypical cases (two of three)",
                             int(published[theirs]), int(mine[ours])))
    total = int(result.anomaly_flags["concordant"].sum())
    rows.append(_row("atypical cases, total", published_anomalies["concordant_total"], total))
    band = published_anomalies["sensitivity_band"]
    for rate, published_total in zip(band["contamination"], band["totals"], strict=True):
        rows.append(_row(f"atypical cases at contamination {rate:g}", published_total,
                         result.sensitivity.get(rate)))
    study = prepared.study_table.set_index("study_id").loc[result.anomaly_flags.index]
    flagged = result.anomaly_flags["concordant"] == 1
    with (package / "anomaly_aggregate_profile.csv").open(encoding="utf-8", newline="") as fh:
        published_profile = {r["attribute"]: r for r in csv.DictReader(fh)}
    for attribute, ref in rep.anomaly_profile_map.items():
        values = (study[ref.variable] == ref.category) if ref.category else (study[ref.variable] == 1)
        for group, selector, column in (("atypical", flagged, "anomalies_pct_n49"),
                                        ("rest", ~flagged, "rest_pct_n1089")):
            numerator = int(values[selector].sum())
            rows.append(_row(f"{attribute}: {group} %", float(published_profile[attribute][column]),
                             round(100 * numerator / max(int(selector.sum()), 1), 1), count=False,
                             withheld=0 < numerator < min_cell))
    for name, numbers in result.extra_anomalies.items():
        rows.append(_row(f"atypical cases in space `{name}`",
                         targets["anomalies_space2"]["concordant_total"]["value"],
                         numbers["concordant"]))

    # Cohort composition.
    published_cohorts = pd.read_csv(package / "cohort_composition_by_segment_pct.csv")
    composition = result.composition.set_index(["cohort", "segment"])
    cohort_column = published_cohorts.columns[0]      # named by the published file, not here
    for row in published_cohorts.to_dict("records"):
        for name, label in label_of.items():
            cell_key = (row[cohort_column], our_name[match[label]])
            cell = composition.loc[cell_key] if cell_key in composition.index else None
            rows.append(_row(f"cohort {int(row[cohort_column])}: share of {name} %", float(row[name]),
                             round(float(cell["share_pct"]), 1) if cell is not None else None,
                             count=False,
                             withheld=cell is not None and 0 < int(cell["n"]) < min_cell))

    # Topics, matched by their terms: topic numbers depend on the initialisation.
    model = result.topic_model
    if model is not None:
        rows.append(_row("vocabulary terms", targets["text"]["vocabulary_terms"]["value"],
                         model.counts["vocabulary"], count=False))
        published_terms = pd.read_csv(package / "ch6_lda_termes.csv")
        theirs_terms = [r.termes.split(", ") for r in published_terms.itertuples()]
        ours_terms = [part.sort_values("rank")["term"].tolist()
                      for _, part in model.terms.groupby("topic")]
        overlap = np.array([[len(set(a) & set(b)) for b in ours_terms] for a in theirs_terms])
        r_idx, c_idx = linear_sum_assignment(-overlap)
        for r, c in zip(r_idx, c_idx, strict=True):
            identical = theirs_terms[r] == ours_terms[c]
            rows.append(Row(f"topic {published_terms['theme'].iloc[r]}: top terms in common",
                            len(theirs_terms[r]), int(overlap[r, c]),
                            "PASS" if identical else "FAIL", count=False))
    return rows


def replication_rows(pack: Pack, data_dir: Path, *, analysis: bool = True) -> list[Row]:
    """Run preparation and analysis in replication mode in a temporary directory and compare."""
    if pack.replication is None or pack.replication.targets is None:
        raise PipelineError("this pack has no replication targets")
    with pack.resolve(pack.replication.targets).open(encoding="utf-8") as fh:
        targets = yaml.safe_load(fh)
    with tempfile.TemporaryDirectory(prefix="polisight-replicate-") as tmp:
        prepared = prepare(pack, data_dir, Path(tmp) / "run", Path(tmp) / "vault",
                           mode="replication")
        rows = _preparation_rows(pack, targets, prepared)
        if analysis:
            rows += _analysis_rows(pack, targets, prepared, analyse(Path(tmp) / "run", pack))
    return rows


def format_table(rows: list[Row], min_cell: int) -> str:
    width = max(len(r.target) for r in rows)
    lines = [f"{'target':<{width}}  {'published':>10}  {'obtained':>10}  status",
             "-" * (width + 32)]
    for r in rows:
        lines.append(f"{r.target:<{width}}  {_display(r, r.published, min_cell):>10}  "
                     f"{_display(r, r.obtained, min_cell):>10}  {r.status}")
    judged = [r for r in rows if r.status != "INFO"]
    passed = sum(r.status == "PASS" for r in judged)
    lines.append("-" * (width + 32))
    informative = len(rows) - len(judged)
    lines.append(f"{passed} of {len(judged)} targets pass"
                 + (f"; {informative} reported for information" if informative else ""))
    return "\n".join(lines)
