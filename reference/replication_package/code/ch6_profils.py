#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""§ 6.1 suite : profils des 5 segments, robustesse ACP, GMM diagonal, exports."""
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans, AgglomerativeClustering
from sklearn.mixture import GaussianMixture
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.decomposition import PCA

SEED = 42
P = "/home/claude/pipeline/outputs"
X = pd.read_csv(f"{P}/matrice_analyse_espace1.csv", index_col=0)
base = pd.read_csv(f"{P}/base_etude_enrichie_pseudonymisee.csv").set_index("id_etude")
Xv = X.values
K = 5

km = KMeans(n_clusters=K, n_init=50, random_state=SEED).fit(Xv)
cah = AgglomerativeClustering(n_clusters=K, linkage="ward").fit(Xv)
gmm_d = GaussianMixture(n_components=K, covariance_type="diag",
                        n_init=10, random_state=SEED).fit(Xv)
gd = gmm_d.predict(Xv)
print("ARI km-cah:", round(adjusted_rand_score(km.labels_, cah.labels_),3),
      "| km-gmm(diag):", round(adjusted_rand_score(km.labels_, gd),3),
      "| cah-gmm(diag):", round(adjusted_rand_score(cah.labels_, gd),3))

# --------- robustesse : ACP 70-80 % puis k-means ---------
pca = PCA(random_state=SEED).fit(Xv)
cum = np.cumsum(pca.explained_variance_ratio_)
n70 = int(np.searchsorted(cum, 0.70) + 1)
n80 = int(np.searchsorted(cum, 0.80) + 1)
print(f"ACP : {n70} composantes pour 70 %, {n80} pour 80 % de variance")
Z = PCA(n_components=n80, random_state=SEED).fit_transform(Xv)
km_p = KMeans(n_clusters=K, n_init=50, random_state=SEED).fit(Z)
print("ARI espace complet vs ACP:", round(adjusted_rand_score(km.labels_, km_p.labels_),3))

# --------- profils des segments (variables d'origine) ---------
base = base.loc[X.index]
base["segment"] = km.labels_
prof = []
for s in range(K):
    d = base[base["segment"] == s]
    prof.append({
        "segment": s, "effectif": len(d),
        "part_pop_%": round(100*len(d)/len(base),1),
        "age_label_med": d["age_au_label"].median(),
        "employes_med": d["employes"].median(),
        "part_alger_%": round(100*d["implantation_alger"].mean(),1),
        "part_femmes_%": round(100*(d["genre"]=="femme").mean(),1),
        "avancement_med": d["avancement_ord"].median(),
        "forme_med": d["forme_ord"].median(),
        "cohorte_med": d["cohorte"].median(),
        "benef_asf_%": round(100*d["benef_asf"].mean(),1),
        "renouvellement_%": round(100*d["renouvellement"].mean(),1),
        "present_fin_%": round(100*d["present_base_fin"].mean(),1),
        "completude_med": round(d["completude_dossier"].median(),2) if d["completude_dossier"].notna().any() else np.nan,
        "secteur_top": d["famille_secteur"].mode().iloc[0] if len(d) else "",
        "secteur_top_%": round(100*(d["famille_secteur"]==d["famille_secteur"].mode().iloc[0]).mean(),1),
    })
prof = pd.DataFrame(prof)
print("\n=== PROFILS DES 5 SEGMENTS (k-means) ===")
print(prof.to_string(index=False))

# distribution sectorielle par segment (top3)
print("\n=== top secteurs par segment ===")
for s in range(K):
    d = base[base["segment"]==s]
    t = d["famille_secteur"].value_counts(normalize=True).head(3)
    print(f"S{s}:", {k: f"{v*100:.0f}%" for k,v in t.items()})

# régions par segment
print("\n=== régions par segment ===")
for s in range(K):
    d = base[base["segment"]==s]
    t = d["region"].value_counts(normalize=True).head(3)
    print(f"S{s}:", {k: f"{v*100:.0f}%" for k,v in t.items()})

# silhouette par segment
from sklearn.metrics import silhouette_samples
sil = silhouette_samples(Xv, km.labels_)
print("\nsilhouette moyenne par segment:",
      {s: round(sil[km.labels_==s].mean(),3) for s in range(K)})

# concordance segment par segment (stabilité inter-méthodes) : part des paires km retrouvées en CAH
from collections import Counter
cross = pd.crosstab(km.labels_, cah.labels_)
print("\ncroisement km x CAH:\n", cross)

# exports
base[["segment"]].to_csv(f"{P}/ch6_segments_kmeans5.csv")
prof.to_csv(f"{P}/ch6_profils_segments.csv", index=False)
pd.DataFrame({"labels_km": km.labels_, "labels_cah": cah.labels_,
              "labels_gmm_diag": gd}, index=X.index).to_csv(f"{P}/ch6_labels_3methodes.csv")
print("\nexports ch6 écrits")
