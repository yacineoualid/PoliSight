#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""§ 6.2 suite : anomalies espace 2 (trajectoires), UMAP, tendances par cohortes, LDA."""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.cluster import DBSCAN
from sklearn.neighbors import NearestNeighbors

SEED = 42
P = "/home/claude/pipeline/outputs"
NAVY = "#1F3864"; BLUE = "#2E5496"; RED = "#B0563F"; GREY = "#44546A"
COLORS = {1:"#2E5496", 4:"#B0563F", 0:"#3D7A46", 3:"#8A6FB3", 2:"#C89B3C"}
NOM = {1:"S1", 4:"S2", 0:"S3", 3:"S4", 2:"S5"}

X1 = pd.read_csv(f"{P}/matrice_analyse_espace1.csv", index_col=0)
X2 = pd.read_csv(f"{P}/matrice_analyse_espace2.csv", index_col=0)
seg = pd.read_csv(f"{P}/ch6_segments_kmeans5.csv", index_col=0)["segment"]
fl1 = pd.read_csv(f"{P}/ch6_anomalies_espace1.csv", index_col=0)
base = pd.read_csv(f"{P}/base_etude_enrichie_pseudonymisee.csv").set_index("id_etude").loc[X1.index]
base["segment"] = seg.values

# ---------- 1) Espace 2 : anomalies de trajectoire ----------
def eps_coude(Z, minpts=8):
    nn = NearestNeighbors(n_neighbors=minpts).fit(Z)
    d, _ = nn.kneighbors(Z); dk = np.sort(d[:, -1])
    x = np.arange(len(dk)); x = x/x.max()
    y = (dk-dk.min())/(dk.max()-dk.min()+1e-12)
    return float(dk[np.argmax(np.abs(y-x))])

Z2 = X2.values
a_db = (DBSCAN(eps=eps_coude(Z2), min_samples=8).fit(Z2).labels_ == -1)
a_if = (IsolationForest(contamination=0.05, n_estimators=300, random_state=SEED)
        .fit(Z2).predict(Z2) == -1)
a_lof = (LocalOutlierFactor(n_neighbors=15, contamination=0.05).fit_predict(Z2) == -1)
conc2 = ((a_db.astype(int)+a_if.astype(int)+a_lof.astype(int)) >= 2)
print(f"Espace 2 (n={len(X2)}): DBSCAN={a_db.sum()} IF={a_if.sum()} LOF={a_lof.sum()} "
      f"-> concordantes={conc2.sum()} ({100*conc2.mean():.1f} %)")
b2 = base.loc[X2.index]
ano2 = b2[conc2]
print("croissance méd anomalies:", ano2["croissance_ca"].median(),
      "| normales:", b2[~conc2]["croissance_ca"].median())
print("croissances extrêmes parmi anomalies:",
      sorted(ano2["croissance_ca"].dropna().round(2).tolist())[:3], "...",
      sorted(ano2["croissance_ca"].dropna().round(2).tolist())[-3:])
print("segments des anomalies esp2:", ano2["segment"].map(NOM).value_counts().to_dict())
pd.Series(conc2, index=X2.index, name="anomalie_esp2").to_csv(f"{P}/ch6_anomalies_espace2.csv")

# ---------- 2) UMAP : structure + anomalies ----------
import umap
red = umap.UMAP(n_neighbors=30, min_dist=0.15, random_state=SEED)
U = red.fit_transform(X1.values)
fig, axes = plt.subplots(1, 2, figsize=(14, 6), dpi=190)
ax = axes[0]
for s in [1, 4, 0, 3, 2]:
    m = (seg == s).values
    ax.scatter(U[m, 0], U[m, 1], s=10, alpha=.6, color=COLORS[s],
               label=f"{NOM[s]} (n={m.sum()})")
ax.set_title("a) Les cinq segments", fontfamily="serif", fontsize=13,
             color=NAVY, fontweight="bold")
ax.legend(fontsize=9)
ax = axes[1]
m_ano = fl1["anomalie_concordante"].values == 1
ax.scatter(U[~m_ano, 0], U[~m_ano, 1], s=8, alpha=.35, color="#9AB0CC",
           label=f"population (n={int((~m_ano).sum())})")
ax.scatter(U[m_ano, 0], U[m_ano, 1], s=34, alpha=.95, color=RED, marker="^",
           label=f"anomalies concordantes (n={int(m_ano.sum())})")
ax.set_title("b) Anomalies concordantes (≥ 2 méthodes)", fontfamily="serif",
             fontsize=13, color=NAVY, fontweight="bold")
ax.legend(fontsize=9)
for a in axes:
    a.set_xlabel("UMAP 1", fontfamily="serif"); a.set_ylabel("UMAP 2", fontfamily="serif")
    a.spines[["top", "right"]].set_visible(False)
fig.suptitle("Figure 6.3 — Projection UMAP de la population (espace 1, n = 1 138)",
             fontfamily="serif", fontsize=15, color=NAVY, fontweight="bold", y=1.02)
plt.tight_layout()
plt.savefig("/home/claude/these/fig_6_3_umap.png", bbox_inches="tight")
print("fig 6.3 (UMAP) ok")

# ---------- 3) Tendances : composition des cohortes ----------
ct = pd.crosstab(base["cohorte"], base["segment"].map(NOM), normalize="index")*100
ct = ct[["S1", "S2", "S3", "S4", "S5"]]
print("\nComposition des cohortes (%):\n", ct.round(1))
fig, ax = plt.subplots(figsize=(11, 5.6), dpi=190)
bottom = np.zeros(len(ct))
cmap = {"S1": COLORS[1], "S2": COLORS[4], "S3": COLORS[0], "S4": COLORS[3], "S5": COLORS[2]}
for c in ct.columns:
    ax.bar(ct.index.astype(int).astype(str), ct[c], bottom=bottom,
           color=cmap[c], label=c, width=.65)
    bottom += ct[c].values
ax.set_ylabel("part de la cohorte (%)", fontfamily="serif", fontsize=12)
ax.set_xlabel("cohorte de labellisation (2026 : année partielle)", fontfamily="serif", fontsize=12)
ax.set_title("Figure 6.4 — Composition des cohortes de labellisation par segment\n",
             fontfamily="serif", fontsize=14.5, color=NAVY, fontweight="bold")
ax.legend(ncols=5, fontsize=10, loc="upper center", bbox_to_anchor=(0.5, -0.12))
ax.spines[["top", "right"]].set_visible(False)
for t in ax.get_xticklabels()+ax.get_yticklabels(): t.set_fontfamily("serif")
plt.tight_layout()
plt.savefig("/home/claude/these/fig_6_4_cohortes.png", bbox_inches="tight")
print("fig 6.4 (cohortes) ok")

# ---------- 4) LDA sur le corpus ----------
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.decomposition import LatentDirichletAllocation
corpus = pd.read_csv(f"{P}/corpus_descriptions.csv")
STOP = ("le la les de des du un une et en pour dans sur avec par au aux ce cette ces qui que "
        "est sont a d l plus notre nos nous vous il elle ils elles se son sa ses leur leurs "
        "ou où donc ainsi afin comme aussi tout tous toute toutes autre autres via chez entre "
        "grace sans sous vers meme etre avoir fait faire permet permettant offre offrant "
        "solution solutions plateforme application startup entreprise entreprises projet "
        "service services produit produits algerie algerien algerienne base premier premiere "
        "travers propose proposons developpement creation innovante innovant").split()
import unicodedata, re
def clean(t):
    t = unicodedata.normalize("NFKD", str(t).lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z ]", " ", t)
texts = corpus["description"].map(clean)
vec = CountVectorizer(stop_words=STOP, min_df=8, max_df=0.4, ngram_range=(1, 2))
M = vec.fit_transform(texts)
print("\nLDA : vocabulaire =", M.shape[1], "termes,", M.shape[0], "documents")
K_T = 7
lda = LatentDirichletAllocation(n_components=K_T, random_state=SEED,
                                learning_method="batch", max_iter=60).fit(M)
mots = np.array(vec.get_feature_names_out())
print("=== thèmes LDA (10 premiers termes) ===")
topics = []
for t in range(K_T):
    top = mots[lda.components_[t].argsort()[::-1][:10]]
    topics.append(list(top))
    print(f"T{t+1}:", ", ".join(top))
doc_topics = lda.transform(M)
corpus["theme_dominant"] = doc_topics.argmax(1) + 1
# thème dominant par cohorte
tc = pd.crosstab(corpus["cohorte"], corpus["theme_dominant"], normalize="index")*100
print("\nthème dominant par cohorte (%):\n", tc.round(1))
corpus[["id_etude", "theme_dominant"]].to_csv(f"{P}/ch6_lda_themes.csv", index=False)
pd.DataFrame({"theme": [f"T{i+1}" for i in range(K_T)],
              "termes": [", ".join(t) for t in topics]}).to_csv(
    f"{P}/ch6_lda_termes.csv", index=False)
print("exports LDA écrits")
