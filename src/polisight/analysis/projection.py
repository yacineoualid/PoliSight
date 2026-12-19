"""Two-dimensional projections for visual inspection (§4.2.5).

A projection supports reading; it is never the basis of a finding. Coordinates
are unit-level and stay in the analysis store.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA

from polisight.core.pack import ProjectionSpec


def project(x: pd.DataFrame, spec: ProjectionSpec, seed: int, *, with_umap: bool) -> pd.DataFrame:
    coordinates = pd.DataFrame(index=x.index)
    pca = PCA(n_components=2, random_state=seed).fit_transform(x.to_numpy())
    coordinates["pca_1"], coordinates["pca_2"] = pca[:, 0], pca[:, 1]
    if with_umap:
        try:
            import umap
        except ImportError as exc:  # optional dependency
            raise RuntimeError("UMAP was requested but umap-learn is not installed") from exc
        # A fixed random state makes UMAP reproducible on one platform (and single-threaded).
        embedding = umap.UMAP(n_neighbors=spec.umap_neighbors, min_dist=spec.umap_min_dist,
                              random_state=seed).fit_transform(x.to_numpy())
        coordinates["umap_1"], coordinates["umap_2"] = embedding[:, 0], embedding[:, 1]
    return coordinates.astype(np.float64)
