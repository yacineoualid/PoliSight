# Replication Package — Unsupervised Machine Learning as a Complement to Public Program Evaluation (Algeria's Startup Support Scheme)

Anonymized replication package accompanying a manuscript under double-anonymized review.

## What this package contains

Firm-level administrative data underlying the study were provided by Algerian public
institutions under confidentiality restrictions and cannot be shared (see the article's
Data Availability statement). This package therefore contains everything except the
restricted microdata: the full code, the complete processing documentation, and the
aggregate outputs that constitute the numbers behind every table and figure of the article.

```
code/                       Full analysis code (Python 3, fixed seed = 42)
  pipeline_pretraitement.py   End-to-end preparation pipeline: ingestion, cleaning,
                              record linkage, feature engineering, pseudonymization,
                              analysis-matrix construction (~600 lines, logged)
  ch6_segmentation.py         k selection (elbow / silhouette / bootstrap ARI),
                              k-means x Ward x GMM triangulation
  ch6_profils.py              Segment profiling on original variables; PCA robustness
  ch6_anomalies.py            Within-segment anomaly detection (DBSCAN per-segment
                              k-distance elbow, Isolation Forest, LOF; 2-of-3
                              concordance rule; contamination sensitivity 3-8%)
  ch6_tendances.py            Documented-subspace outliers, UMAP, cohort analysis,
                              LDA topic modeling (7 topics)

docs/                       Processing documentation (aggregate level only)
  journal_pretraitement.txt   Step-by-step preprocessing log (French)
  audit_qualite.csv           24 quality-control checkpoints with values
  dictionnaire_variables.csv  Variable dictionary of the analysis matrices
  table_passage_secteurs.csv  Versioned 32-to-9 sector mapping table

aggregate_outputs/          Numbers behind the article's tables and figures
  ch6_selection_k.csv                    Figure 1 (inertia, silhouette by k)
  ch6_profils_segments.csv               Table 1 (segment profiles)
  anomaly_aggregate_profile.csv          Table 2 (anomaly vs. rest, aggregate)
  ch6_anomalies_par_segment.csv          Section 5.3 (detection by segment, eps values)
  cohort_composition_by_segment_pct.csv  Figure 3 (cohort composition)
  ch6_lda_termes.csv                     Table 4 (topic top-terms)

figures/                    Article figures (PNG, 300 dpi)
```

## Reproducibility

- All randomness is controlled by a single seed (42): k-means initializations,
  bootstrap resampling, Isolation Forest, LDA, UMAP.
- `pipeline_pretraitement.py` reads the four restricted source files (B1-B4) and writes
  the analysis matrices plus the log and audit files included here in `docs/`. Researchers
  granted access to the restricted data by the data-providing institutions can re-execute
  the entire chain and obtain the matrices, then run the four `ch6_*.py` scripts to
  reproduce every statistic in the article.
- Without the restricted data, the code documents every transformation and parameter,
  and `aggregate_outputs/` reproduces the article's tables and figures directly.

## Requirements

See `requirements.txt`. Python 3.10+; runs in minutes on an ordinary workstation.

## Ethics and data protection

Processing complies with Algeria's personal-data law (Law 18-07 of 2018): whitelist
minimization at ingestion, pseudonymization by random study IDs (the correspondence
table is not part of this package and is stored encrypted, separately, for
destruction at project end), aggregation rules, and a minimum-cell rule of five for
all reported profiles.

## License

Code: MIT License (see LICENSE). Documentation and aggregate outputs: CC BY 4.0.

## Citation

Citation information will be added upon publication of the article.
