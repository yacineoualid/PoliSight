"""Segmentation: choice of k, three methods, triangulation, robustness (§6.1).

Parameters are those of the thesis by default. Nothing here is tuned on a
dataset: differences from published values are reported, not corrected.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_samples,
    silhouette_score,
)
from sklearn.mixture import GaussianMixture

from polisight.core.pack import SegmentationSpec


def k_selection_table(x: np.ndarray, spec: SegmentationSpec, seed: int) -> pd.DataFrame:
    """Inertia, silhouette, Davies-Bouldin and Calinski-Harabasz for each k of the range."""
    rows = []
    for k in range(spec.k_range[0], spec.k_range[1] + 1):
        km = KMeans(n_clusters=k, n_init=spec.n_init, random_state=seed).fit(x)
        rows.append({
            "k": k,
            "inertia": float(km.inertia_),
            "silhouette": float(silhouette_score(x, km.labels_)),
            "davies_bouldin": float(davies_bouldin_score(x, km.labels_)),
            "calinski_harabasz": float(calinski_harabasz_score(x, km.labels_)),
        })
    return pd.DataFrame(rows)


def nearest_centroid(x: np.ndarray, centres: np.ndarray) -> np.ndarray:
    """Label of the nearest centre for every row, by squared Euclidean distance."""
    if x.size * len(centres) <= 50_000_000:
        return np.argmin(((x[:, None, :] - centres[None]) ** 2).sum(-1), axis=1)
    out = np.empty(len(x), dtype=int)
    for start in range(0, len(x), 4096):
        block = x[start:start + 4096]
        out[start:start + 4096] = np.argmin(((block[:, None, :] - centres[None]) ** 2).sum(-1), axis=1)
    return out


def stability(x: np.ndarray, k: int, spec: SegmentationSpec, seed: int) -> dict[str, float]:
    """Stability of k-means under resampling (§6.1.1), the deciding criterion for k.

    Each resample is a subsample without replacement. k-means is fitted on it, every
    unit is assigned to its nearest centre, and the partition is compared with the
    reference partition by the adjusted Rand index. `ari_*` uses all units, as the
    thesis does; `held_out_*` uses only the units left out of the resample.
    """
    reference = KMeans(n_clusters=k, n_init=spec.n_init, random_state=seed).fit(x).labels_
    rng = np.random.RandomState(seed)
    size = int(spec.stability_fraction * len(x))
    all_units, held_out = [], []
    for b in range(spec.stability_resamples):
        idx = rng.choice(len(x), size, replace=False)
        km = KMeans(n_clusters=k, n_init=spec.stability_n_init, random_state=b).fit(x[idx])
        labels = nearest_centroid(x, km.cluster_centers_)
        all_units.append(adjusted_rand_score(reference, labels))
        out = np.setdiff1d(np.arange(len(x)), idx)
        if len(out) > 1:
            held_out.append(adjusted_rand_score(reference[out], labels[out]))
    return {
        "k": k,
        "ari_mean": float(np.mean(all_units)),
        "ari_sd": float(np.std(all_units)),
        "held_out_mean": float(np.mean(held_out)) if held_out else float("nan"),
        "held_out_sd": float(np.std(held_out)) if held_out else float("nan"),
        "resamples": spec.stability_resamples,
        "fraction": spec.stability_fraction,
    }


def choose_k(stabilities: list[dict[str, float]], silhouette: dict[int, float] | None = None) -> int:
    """The candidate with the highest mean stability.

    Ties go to the lowest dispersion, then to the highest silhouette, then to the smallest k.
    """
    quality = silhouette or {}
    best = max(stabilities, key=lambda s: (round(s["ari_mean"], 6), -round(s["ari_sd"], 6),
                                           quality.get(int(s["k"]), 0.0), -s["k"]))
    return int(best["k"])


def matched_diagonal(a: np.ndarray, b: np.ndarray) -> tuple[int, int]:
    """Units on which two partitions agree: best one-to-one matching, and sum of row maxima."""
    table = pd.crosstab(a, b).to_numpy()
    rows, cols = linear_sum_assignment(-table)
    return int(table[rows, cols].sum()), int(table.max(axis=1).sum())


@dataclass
class Segmentation:
    k: int
    kmeans: np.ndarray
    ward: np.ndarray
    gmm: np.ndarray
    gmm_probability: np.ndarray
    silhouette: float
    silhouette_by_segment: dict[int, float]
    triangulation: list[dict[str, object]]
    gmm_full: dict[str, object]
    pca: dict[str, object]
    notes: list[str] = field(default_factory=list)


def _sample(x: np.ndarray, limit: int, seed: int) -> np.ndarray | None:
    """Row positions of a documented random subsample when the data exceed `limit`."""
    if len(x) <= limit:
        return None
    return np.sort(np.random.RandomState(seed).choice(len(x), limit, replace=False))


def segment(x: np.ndarray, k: int, spec: SegmentationSpec, seed: int) -> Segmentation:
    """k-means, Ward and a Gaussian mixture at the retained k, with their agreement."""
    notes: list[str] = []
    km = KMeans(n_clusters=k, n_init=spec.n_init, random_state=seed).fit(x)
    sub = _sample(x, spec.max_units_quadratic, seed)
    if sub is None:
        ward = AgglomerativeClustering(n_clusters=k, linkage="ward").fit(x).labels_
        sil_samples = silhouette_samples(x, km.labels_)
        sil = float(silhouette_score(x, km.labels_))
    else:
        # Ward and the silhouette are quadratic: fitted on a subsample, extended by centroids.
        notes.append(f"quadratic methods computed on a random subsample of {len(sub)} units")
        fitted = AgglomerativeClustering(n_clusters=k, linkage="ward").fit(x[sub]).labels_
        centres = np.vstack([x[sub][fitted == j].mean(axis=0) for j in range(k)])
        ward = nearest_centroid(x, centres)
        sil_samples = np.full(len(x), np.nan)
        sil_samples[sub] = silhouette_samples(x[sub], km.labels_[sub])
        sil = float(np.nanmean(sil_samples))
    gmm_model = GaussianMixture(n_components=k, covariance_type="diag", n_init=spec.gmm_n_init,
                                random_state=seed).fit(x)
    gmm = gmm_model.predict(x)
    probability = gmm_model.predict_proba(x).max(axis=1)

    triangulation = []
    for name_a, a, name_b, b in (("kmeans", km.labels_, "ward", ward),
                                 ("kmeans", km.labels_, "gmm_diag", gmm),
                                 ("ward", ward, "gmm_diag", gmm)):
        one_to_one, row_max = matched_diagonal(a, b)
        triangulation.append({"pair": f"{name_a}-{name_b}", "ari": float(adjusted_rand_score(a, b)),
                              "matched_one_to_one": one_to_one, "matched_row_maxima": row_max,
                              "n": len(x)})

    # Full covariance is attempted and reported: with many indicator columns it tends to diverge.
    try:
        full = GaussianMixture(n_components=k, covariance_type="full", n_init=5,
                               random_state=seed).fit(x)
        full_labels = full.predict(x)
        gmm_full: dict[str, object] = {
            "converged": bool(full.converged_),
            "ari_with_kmeans": float(adjusted_rand_score(km.labels_, full_labels)),
            "smallest_component": int(np.bincount(full_labels, minlength=k).min()),
        }
    except (ValueError, np.linalg.LinAlgError) as exc:
        gmm_full = {"converged": False, "error": type(exc).__name__}

    fitted_pca = PCA(random_state=seed).fit(x)
    cumulative = np.cumsum(fitted_pca.explained_variance_ratio_)
    components = int(np.searchsorted(cumulative, spec.pca_variance) + 1)
    reduced = PCA(n_components=components, random_state=seed).fit_transform(x)
    km_reduced = KMeans(n_clusters=k, n_init=spec.n_init, random_state=seed).fit(reduced)
    pca: dict[str, object] = {"variance": spec.pca_variance, "components": components,
           "ari_with_full_space": float(adjusted_rand_score(km.labels_, km_reduced.labels_))}

    by_segment = {int(j): float(np.nanmean(sil_samples[km.labels_ == j])) for j in range(k)}
    return Segmentation(k, km.labels_, ward, gmm, probability, sil, by_segment, triangulation,
                        gmm_full, pca, notes)


def canonical_names(labels: np.ndarray, x: np.ndarray) -> dict[int, str]:
    """Names S1, S2, ... by decreasing size; ties by the centroid, so that names do not
    depend on the arbitrary label numbers of the algorithm."""
    sizes = np.bincount(labels)
    order = sorted(range(len(sizes)),
                   key=lambda j: (-int(sizes[j]), tuple(np.round(x[labels == j].mean(axis=0), 9))))
    return {int(j): f"S{rank + 1}" for rank, j in enumerate(order)}


def borderline_units(seg: Segmentation, threshold: float) -> np.ndarray:
    """Units whose membership is uncertain: low mixture probability, or k-means and Ward
    disagree once their segments are matched one to one (§4.2.3)."""
    table = pd.crosstab(seg.kmeans, seg.ward)
    rows, cols = linear_sum_assignment(-table.to_numpy())
    match = {table.index[r]: table.columns[c] for r, c in zip(rows, cols, strict=True)}
    disagree = np.array([match.get(a) != b for a, b in zip(seg.kmeans, seg.ward, strict=True)])
    return disagree | (seg.gmm_probability < threshold)
