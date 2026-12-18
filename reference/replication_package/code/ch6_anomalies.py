#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
§ 6.2 — Détection d'anomalies intra-segments (espace 1) et sur l'espace 2.
Protocole 4.2.4 / 4.3.4 : DBSCAN (eps par courbe des k-distances, coude),
Isolation Forest (contamination bornée), LOF en appoint ;
anomalie retenue si concordance d'au moins 2 méthodes.
"""
import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor, NearestNeighbors

SEED = 42
P = "/home/claude/pipeline/outputs"
X = pd.read_csv(f"{P}/matrice_analyse_espace1.csv", index_col=0)
seg = pd.read_csv(f"{P}/ch6_segments_kmeans5.csv", index_col=0)["segment"]
base = pd.read_csv(f"{P}/base_etude_enrichie_pseudonymisee.csv").set_index("id_etude").loc[X.index]
base["segment"] = seg.values

# mapping segments k-means -> noms S1..S5 (cf. tableau 6.1)
NOM = {1: "S1", 4: "S2", 0: "S3", 3: "S4", 2: "S5"}
MINPTS = 8  # ~ 2*log(n_segment) arrondi ; sensibilité testée plus bas

def eps_coude(Z, minpts=MINPTS):
    """eps = coude de la courbe des distances au k-ième voisin (méthode 4.2.4)."""
    nn = NearestNeighbors(n_neighbors=minpts).fit(Z)
    d, _ = nn.kneighbors(Z)
    dk = np.sort(d[:, -1])
    # coude géométrique : point le plus éloigné de la corde
    x = np.arange(len(dk)); x = x/x.max(); y = (dk-dk.min())/(dk.max()-dk.min()+1e-12)
    dist = np.abs(y - x)
    return float(dk[np.argmax(dist)])

resultats = []
flags = pd.DataFrame(index=X.index,
                     columns=["dbscan", "iforest", "lof"], data=0)

for s in sorted(seg.unique()):
    idx = seg[seg == s].index
    Z = X.loc[idx].values
    n = len(idx)

    eps = eps_coude(Z)
    db = DBSCAN(eps=eps, min_samples=MINPTS).fit(Z)
    a_db = (db.labels_ == -1)

    iforest = IsolationForest(contamination=0.05, n_estimators=300,
                              random_state=SEED).fit(Z)
    a_if = (iforest.predict(Z) == -1)

    lof = LocalOutlierFactor(n_neighbors=20, contamination=0.05)
    a_lof = (lof.fit_predict(Z) == -1)

    flags.loc[idx, "dbscan"] = a_db.astype(int)
    flags.loc[idx, "iforest"] = a_if.astype(int)
    flags.loc[idx, "lof"] = a_lof.astype(int)

    conc = ((a_db.astype(int) + a_if.astype(int) + a_lof.astype(int)) >= 2)
    resultats.append({"segment": NOM[s], "n": n, "eps": round(eps, 2),
                      "dbscan": int(a_db.sum()), "iforest": int(a_if.sum()),
                      "lof": int(a_lof.sum()), "concordantes_2sur3": int(conc.sum()),
                      "part_%": round(100*conc.sum()/n, 1)})

res = pd.DataFrame(resultats)
print("=== Détection intra-segments (espace 1) ===")
print(res.to_string(index=False))

flags["n_methodes"] = flags.sum(axis=1)
flags["anomalie_concordante"] = (flags["n_methodes"] >= 2).astype(int)
print("\nTotal anomalies concordantes (>=2 méthodes) :",
      int(flags['anomalie_concordante'].sum()), "/", len(flags),
      f"({100*flags['anomalie_concordante'].mean():.1f} %)")

# ---- caractérisation des anomalies concordantes (profils agrégés, § 5.5) ----
ano = base[flags["anomalie_concordante"] == 1]
nor = base[flags["anomalie_concordante"] == 0]
print("\n=== Profil agrégé anomalies vs normales ===")
for v in ["employes", "age_au_label", "benef_asf", "renouvellement",
          "present_base_fin", "demande_exo", "implantation_alger"]:
    if base[v].dropna().nunique() <= 2:
        print(f"{v}: ano {100*ano[v].mean():.1f} % vs nor {100*nor[v].mean():.1f} %")
    else:
        print(f"{v}: ano méd {ano[v].median()} vs nor méd {nor[v].median()}")
print("genre femme: ano", f"{100*(ano['genre']=='femme').mean():.1f} %",
      "vs nor", f"{100*(nor['genre']=='femme').mean():.1f} %")
print("répartition par segment:", ano["segment"].map(NOM).value_counts().to_dict())

# ---- sensibilité contamination IF (0.03 / 0.05 / 0.08) ----
print("\n=== Sensibilité (contamination IF) sur total concordant ===")
for c in [0.03, 0.05, 0.08]:
    tot = 0
    for s in sorted(seg.unique()):
        idx = seg[seg == s].index; Z = X.loc[idx].values
        a_db = (DBSCAN(eps=eps_coude(Z), min_samples=MINPTS).fit(Z).labels_ == -1)
        a_if = (IsolationForest(contamination=c, n_estimators=300,
                                random_state=SEED).fit(Z).predict(Z) == -1)
        a_lof = (LocalOutlierFactor(n_neighbors=20, contamination=c)
                 .fit_predict(Z) == -1)
        tot += int(((a_db.astype(int)+a_if.astype(int)+a_lof.astype(int)) >= 2).sum())
    print(f"contamination={c}: {tot} anomalies concordantes")

flags.to_csv(f"{P}/ch6_anomalies_espace1.csv")
res.to_csv(f"{P}/ch6_anomalies_par_segment.csv", index=False)
print("\nexports anomalies écrits")
