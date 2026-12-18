#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Chapitre 6 — § 6.1 Segmentation des start-ups (clustering triangulé)
Exécute : choix de k (coude + silhouette), k-means / CAH-Ward / GMM,
concordance (Rand ajusté), stabilité bootstrap, profils des segments.
Entrées : outputs du pipeline (matrice espace 1 + base d'étude).
Sorties : chiffres pour le manuscrit + fichiers segments/indices.
"""
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans, AgglomerativeClustering
from sklearn.mixture import GaussianMixture
from sklearn.metrics import (silhouette_score, davies_bouldin_score,
                             calinski_harabasz_score, adjusted_rand_score)
from sklearn.decomposition import PCA

SEED = 42
np.random.seed(SEED)
P = "/home/claude/pipeline/outputs"

X = pd.read_csv(f"{P}/matrice_analyse_espace1.csv", index_col=0)
base = pd.read_csv(f"{P}/base_etude_enrichie_pseudonymisee.csv").set_index("id_etude")
Xv = X.values
print("Matrice :", X.shape)

# ---------- 1) Choix de k : coude + silhouette (k-means, n_init=50) ----------
rows = []
for k in range(2, 11):
    km = KMeans(n_clusters=k, n_init=50, random_state=SEED).fit(Xv)
    sil = silhouette_score(Xv, km.labels_)
    db = davies_bouldin_score(Xv, km.labels_)
    ch = calinski_harabasz_score(Xv, km.labels_)
    rows.append({"k": k, "inertie": km.inertia_, "silhouette": sil,
                 "davies_bouldin": db, "calinski": ch})
    print(f"k={k}: inertie={km.inertia_:.0f} sil={sil:.3f} DB={db:.2f} CH={ch:.0f}")
sel = pd.DataFrame(rows)
sel.to_csv(f"{P}/ch6_selection_k.csv", index=False)

# ---------- 2) Triangulation pour les k candidats ----------
def run_all(k):
    km = KMeans(n_clusters=k, n_init=50, random_state=SEED).fit(Xv)
    cah = AgglomerativeClustering(n_clusters=k, linkage="ward").fit(Xv)
    gmm = GaussianMixture(n_components=k, covariance_type="full",
                          n_init=5, random_state=SEED).fit(Xv)
    g = gmm.predict(Xv)
    return km.labels_, cah.labels_, g, gmm

for k in [3, 4, 5, 6]:
    a, b, g, _ = run_all(k)
    print(f"k={k}  ARI km-cah={adjusted_rand_score(a,b):.3f}  "
          f"km-gmm={adjusted_rand_score(a,g):.3f}  cah-gmm={adjusted_rand_score(b,g):.3f}")

# ---------- 3) Stabilité bootstrap du k retenu ----------
def stabilite(k, B=50, frac=0.8):
    km_full = KMeans(n_clusters=k, n_init=50, random_state=SEED).fit(Xv)
    aris = []
    rng = np.random.RandomState(SEED)
    for b in range(B):
        idx = rng.choice(len(Xv), int(frac*len(Xv)), replace=False)
        km_b = KMeans(n_clusters=k, n_init=20, random_state=b).fit(Xv[idx])
        # prédire sur tout l'échantillon via centres bootstrap
        lab_b = np.argmin(((Xv[:, None, :] - km_b.cluster_centers_[None])**2).sum(-1), axis=1)
        aris.append(adjusted_rand_score(km_full.labels_, lab_b))
    return np.mean(aris), np.std(aris)

for k in [3, 4, 5, 6]:
    m, s = stabilite(k, B=30)
    print(f"stabilité k={k}: ARI bootstrap = {m:.3f} ± {s:.3f}")
