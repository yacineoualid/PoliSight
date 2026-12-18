# PoliSight method

This document restates, in English and in full, the method that PoliSight implements. Its source is the doctoral thesis "Using unsupervised learning for the evaluation of public policies: the case of start-up support measures in Algeria" (Y. E. M. Oualid, ISGP Algiers, 2025-2026), which is not in this repository. Section numbers in brackets, such as [§4.2.3], refer to the thesis. The code that the thesis ran is in `reference/replication_package/code/`; where the thesis text and the code differ, the code is the ground truth and the difference is listed in `docs/SPEC.md`, section 6.

A later session that has never seen the thesis should be able to implement and justify every design choice from this document, the replication package and `docs/SPEC.md`.

Contents

1. What the method is for
2. Five principles
3. The process: five phases and two loops
4. Data preparation
5. Feature engineering and the two analysis spaces
6. Segmentation
7. Anomaly detection inside segments
8. Dynamics by cohort
9. Free text
10. Projection
11. The validation loop
12. Data protection
13. From findings to text: formats and worked examples
14. What the method cannot do
15. Parameter reference
16. Glossary of the Algerian case

---

## 1. What the method is for

### 1.1 The problem

Classical evaluation methods (impact studies, cost-benefit analysis, surveys, before-after comparisons) need outcomes, comparison groups and mature data. A young programme has none of them, so in practice its evaluation shrinks to volume counts: statuses granted, applications received, amounts committed [§1.4.1, §3.4.3]. Those methods also summarise by an average effect, which hides heterogeneous populations, and they ignore unstructured data such as free text.

### 1.2 The proposition

Unsupervised learning explores data that carry no ground truth. It segments without preset categories, finds atypical cases without a prior definition of normal, and reads free text. Applied to the administrative records that a programme already produces, it describes the structure of the beneficiary population: the profiles that compose it, the cases that depart from them, and the movements that transform it over time [§1.4.3, §2.1.5].

The thesis tested two hypotheses on one case [Introduction, §4.1.3]:

- H1: unsupervised learning identifies meaningful segments and detects trends and anomalies that the aggregate statistics in use do not show.
- H2: it is a relevant evaluation method, in addition to existing ones, because the knowledge it produces serves the functions of evaluation at low cost.

The case is instrumental: what transfers to other policies is the protocol, not the Algerian numbers [§4.1.3]. PoliSight is that protocol turned into software.

### 1.3 The four functions of evaluation

Every finding is read against the function of evaluation that it serves [§1.1.2, §6.3.3]. PoliSight tags each finding with one or more of them and organises the decision-maker view by them.

| Function | Question it answers | What the method contributes | Example from the thesis |
|---|---|---|---|
| Allocation | Where should resources go, and to whom? | Segments with different needs and the measured exposure of each to every instrument | Equity financing reaches 11.7 % of one segment and 4.7 % of another |
| Steering | Is the programme changing, and how? | Cohort monitoring, re-runnable at each update of the registry | The share of pre-existing firms falls from 23.3 % of the first cohort to 5-8 % afterwards |
| Vigilance | What deserves a closer look? | Concordant anomalies as aggregate attention points; exceptional cases as learning material | 49 firms that accumulate several instruments; 7 exceptional growth trajectories |
| Accountability | Who benefits from what? | A structured description of beneficiaries in place of volume indicators | Reporting by segment; themes of projects read from free text |

### 1.4 Epistemic position

The stance is post-positivist and abductive [§4.1.2]. There is an observable reality, but the data are imperfect and socially constructed, the analyst's choices influence the results, and a discovered structure becomes knowledge only through interpretation. The algorithms generate configurations; the analyst and the experts look for the most plausible reading; that reading becomes a hypothesis to consolidate. Truth is approximate, probabilistic and revisable. This is why the method requires robustness tests and expert review, and why its outputs are hypotheses about structure and never statements of effect.

---

## 2. Five principles

The principles are cross-cutting requirements, applied at every step [§4.1.5]. In PoliSight they are product requirements.

| # | Principle | Statement in the thesis | What it requires of the software |
|---|---|---|---|
| 1 | Transparency | Every choice (variables, preprocessing, algorithms, hyperparameters) is made explicit and justified, so that the unavoidable subjectivity of design is traceable and open to challenge. No silent correction. | Preprocessing journal, quality audit, variable dictionary, versioned mapping tables, run registry (data hash, configuration, code version, seed). Every parameter that produced a result is retrievable from the result. |
| 2 | Triangulation | No result rests on one algorithm or one validation index. | At least two methods of different logic for each task, and their agreement reported: three clusterers compared by adjusted Rand index, three anomaly detectors with a two-of-three rule, several internal indices. |
| 3 | Robustness | Stability is tested by resampling and by varying parameters. An unstable structure supports no recommendation. | Resampling stability and parameter sensitivity are computed for every structure and stored with it. A structure below the stability threshold is not reported as a finding. |
| 4 | Interpretability | Only structures that are intelligible and can be described in economic terms are kept. | Every structure is profiled on the original variables, before standardisation. A segment that has no distinguishing trait on those variables fails the filter. |
| 5 | Inferential prudence | Results are presented for what they are: explored structures and correlations, not demonstrated causal effects. | Outputs describe structure, exposure and composition. Interface, reports and generated text never present them as effects. A causal-wording linter guards generated text. |

Three commitments of scientific integrity complete them [§4.1.6]:

- Fidelity to the data. No structure is forced to confirm a hypothesis. Negative and ambiguous results are reported like conclusive ones. The thesis reports that the Gaussian mixture diverged, and that DBSCAN failed on one segment.
- Confidentiality. Data on firms and founders are processed pseudonymised and reported aggregated.
- Reflexivity. Known biases of the data (self-declaration, inflated headcounts, unstable definitions) are kept in view and discussed with the results.

---

## 3. The process: five phases and two loops

### 3.1 Phases [§4.3, Fig. 4.1]

1. Scoping and data collection. Inventory the sources, obtain access, and document each source: origin, period covered, definitions, known limits.
2. Preparation and exploration. Cleaning, missing values, harmonisation, scaling, feature engineering, principal components to reduce redundancy, and exploratory description.
3. Segmentation by triangulated clustering.
4. Anomaly detection inside each segment.
5. Interpretation, expert validation and recommendations.

A conditional strand, topic modelling, is added when a sufficient text corpus exists [§4.2.6]. In the thesis the corpus was confirmed at 1,136 short descriptions [§5.4.6].

### 3.2 Loops

The sequence is not linear. Two loops are its normal mode of operation, not incidents [§4.3.1]:

- From segmentation back to preparation. First clustering results often reveal preparation defects: a variable that dominates by its scale, residual redundancy, untreated extremes.
- From expert validation back to segmentation. When experts judge a segment uninterpretable or artificial, the parameters, or the choice of variables, are revised.

PoliSight therefore keeps every run, and lets the analyst re-run with changed parameters and compare. A rejected structure is not deleted; it is recorded with the reason.

### 3.3 Order matters: segment first, then detect

Anomaly detection must compare like with like. Searching for outliers in the raw population confuses normal diversity between groups with atypicality. The method therefore segments first and searches for anomalies inside each segment [§4.2.4, §4.3.4, Fig. 4.2].

### 3.4 Tasks, tools, safeguards and deliverables [Fig. 4.5]

| Task | Tools in the thesis | Settings and safeguards | Traceable deliverable |
|---|---|---|---|
| Data preparation | pandas, NumPy | Robust scaling, documented handling of missing values | Analysis matrix and variable dictionary |
| Dimension reduction | PCA (scikit-learn), UMAP (umap-learn) | Components for 70-80 % of explained variance; `n_neighbors` and `min_dist` tested | Retained components, 2-D projections |
| Segmentation | k-means, Ward hierarchical clustering, Gaussian mixtures (scikit-learn) | k by elbow and silhouette; Ward linkage; k-means++ with a high number of initialisations | Concordant partitions, segment profiles |
| Anomaly detection | DBSCAN, Isolation Forest, LOF (scikit-learn) | Radius from the k-distance curve; bounded contamination; inside segments | List of atypical units with double concordance |
| Text analysis (conditional) | LDA | Topic coherence; expert reading of topics | Latent themes of projects |
| Validation and robustness | scikit-learn metrics, SciPy | Bootstrap; adjusted Rand index; sensitivity grids | Robustness report for each result |

Two entries of this grid were planned and not carried out by the thesis scripts: topic coherence (c_v) was not computed, and the Dunn index of Fig. 4.3 was not computed. The scripts compute silhouette, Davies-Bouldin and Calinski-Harabasz. See `docs/SPEC.md`, section 6.

### 3.5 Environment and scale [§4.4]

Python, open-source libraries, pinned versions, fixed random seeds for every non-deterministic algorithm, raw data never modified, an experiment log recording parameters and data version for each run. The thesis case (about a thousand units, a few dozen variables) runs in minutes on an ordinary workstation. This is part of the argument: a public evaluator can repeat the exercise without investing in hardware.

---

## 4. Data preparation

Preparation is the first result of the method, not a preliminary: the audit documents, at the level of the records, what an information system under construction looks like [§5.3.4]. Its rule is constant: no silent correction. Every transformation is written to a journal, every checkpoint to an audit file.

### 4.1 Sources of the Algerian case [§5.1, Table 5.1]

| Id | Source | Content | Coverage |
|---|---|---|---|
| B1 | Consolidated registry of labelled entities, version of 25 June 2025 | 1,138 start-ups labelled 2021-2026 with identification, characterisation (32-category sector, five-level stage, headcount, creation date, province, founder gender), 1,136 short project descriptions (median 53 words), founders' qualifications, links to documents. Further sheets: 79 renewal files, 116 equipment tax-exemption requests, 7 scale-ups, 3,235 innovative-project holders, 219 incubators | Full population |
| B2 | Register of label applications | 1,142 files handled by the national committee, 2021-2023 (521 start-ups, 621 innovative projects), with committee session, region, province, applicant gender | Cohorts 2021-2023 |
| B3 | Portfolio of the Algerian Startup Fund (ASF) | 108 equity participations with a favourable decision, 2021-2024, 29 fully completed variables: commitment (3.2 to 20 million dinars, median 10 million), equity share, disbursement, sector under two parallel nomenclatures | 103 distinct firm names |
| B4 | Financial statements | 286 firm-year lines, fiscal years 2017-2020: production, consumption, value added, turnover of the year and of the previous year, headcount. Two-level headers; fiscal year missing for more than half the lines; 56 multi-year duplicates | 230 firms after deduplication |

Four traits define the preparation workload [§5.1.7]: completeness varies from 100 % to about 50 % between sources; reference lists are not harmonised (32 sector categories in B1, 64 to 77 in B3; bilingual headers); part of the information is self-declared; and the periods covered do not coincide (B1 2021-2026, B2 2021-2023, B3 2021-2024, B4 2017-2020), which forces reasoning by cohort and a precise perimeter for every analysis.

### 4.2 Population of reference and cohorts [§5.2.1, §5.2.2]

The unit of analysis is the labelled start-up. The population is the 1,138 firms of B1, because the label is the passport to every instrument. Entry cohorts by year of label: 300 (2021), 205 (2022), 181 (2023), 174 (2024), 187 (2025), 90 (2026, partial year).

Cohorts do three things: they settle the asynchrony of sources (each enrichment has its own time window), they turn the cohort into a dimension of analysis, and they expose constants. The median age at label is one year in every cohort, and 38 % of firms are labelled in their year of creation.

A partial year is always treated apart in any reading over time, so that truncation is not mistaken for a change of composition [§5.2.5].

### 4.3 Quality audit [§5.3.1]

Before any transformation, each source is audited: completeness of each variable, consistency of codings, plausibility of values, duplicates. Each checkpoint is written to `audit_qualite.csv` with a source, a label and a value. The thesis audit has 24 checkpoints (see `reference/replication_package/docs/audit_qualite.csv`).

The lesson of the audit: a more complete registry is not a cleaner one. Successive consolidation of the file by the services increased coverage and accumulated structural anomalies.

### 4.4 Six preparation steps [§5.3.2, Fig. 5.2, Table 5.2]

Step 1. Restructuring the source files. Turn office files into tables.

- Ghost columns. The main sheet of B1 has 14,889 columns, of which 14,840 have no header and hold about 14,700 scattered cells, inherited from spreadsheet manipulation. The 49 real columns are kept after the content of the purged columns has been inspected to check that no useful value strayed there.
- Multi-level headers. B4 has headers on two rows ("Exercice" / "Exercice-1" as sub-headers). Reading by name is ambiguous, so the file is read by position, three rows skipped, and each column typed at once.
- Multi-year duplicates. The 56 duplicate lines of B4 are resolved by keeping the last available fiscal year for each normalised firm name (286 to 230 lines).

Step 2. Cleaning and standardising codings.

- Gender appears under six spellings and is recoded into three values: man, woman, mixed team. "Mixed" is any value containing "mixte" or "/", or both "homme" and "femme".
- 320 province values are prefixed with a numeric code and a tabulation ("16 [tab] Alger"), giving 88 raw labels for 58 real provinces. The code is removed, the label upper-cased, accents stripped, spaces collapsed.

Step 3. Harmonising reference lists.

- Sectors. The 32 categories of B1 have a median of about ten firms each, too few for analysis, and do not map one-to-one onto the fund's nomenclatures. A mapping table groups them into 9 families. The table materialises a decision of the analyst, so it is versioned, exported and open to challenge (`reference/replication_package/docs/table_passage_secteurs.csv`).
- Overloaded column. In the exemption sheet, the "AVIS" column mixes 43 processing dates, 10 "OK" marks and 59 empty values. It is split into a status and a date. Aggregation by firm shows that 116 request lines correspond to 23 firms.

Step 4. Consistency checks against closed reference lists. A value outside a closed list is a signal of structural anomaly, not a new category.

- Shifted columns. 14 values fall outside the lists, 7 in "stage of the project" and 7 in "legal form": names of persons, document URLs, a whole project description. They reveal column shifts from copy-paste. Potentially the whole row is misaligned, so the row is flagged for manual realignment and the offending value set to missing; the column is not merely purged.
- 9 duplicated label numbers, to be decided case by case between legitimate re-labelling, input error and true duplicate. They are flagged, not removed.
- Validity bounds from the regulation. 4 firms are more than 8 years old at label, against the regulatory criterion of 8 years. Their age is set to missing and the cases flagged for verification. Negative ages are treated the same way.
- 13 unparsable dates, 13 non-numeric headcounts (set to missing), 5 headcounts above 50 (maximum 160, consistent with the ceiling of 250): verified, plausible, kept.
- Extreme values that are verified and plausible are kept. In a method whose aim includes anomaly detection, trimming atypical values would destroy the object of study.

Step 5. Missing values. Three ranked rules:

1. Recover the value by cross-checking sources when possible.
2. Documented imputation only for categorical variables with few missing values, through an explicit "not stated" category.
3. For numeric variables, no imputation by mean or median at the level of the analysis variables. It would create artificially normal points in the core of clusters and distort anomaly detection. The perimeter is restricted instead, and availability is itself coded as an indicator variable.

Ambiguous zeros are never imputed. B4 holds 232 zero turnovers, and nothing separates structural zeros (no activity) from disguised non-response. The decision is coded: an indicator "documented, strictly positive turnover"; growth computed only on pairs of strictly positive turnovers (32 after deduplication); ambiguous zeros excluded from every statistic of amounts.

One technical exception concerns the final matrix and is described in section 5.4 below.

Step 6. Scaling and encoding. Numeric variables span incommensurable orders of magnitude. Distance-based algorithms would be dominated by monetary variables. The pipeline applies robust standardisation (centre on the median, divide by the interquartile range), preceded by a log(1+x) transform for monetary and headcount variables. The choice preserves extreme values without letting them crush the scales. Harmonised categorical variables are one-hot encoded.

### 4.5 Record linkage [§5.2.3, Fig. 5.4]

Linkage uses successive keys:

1. An exact key where one exists. B1 and B2 share the label number.
2. A normalised name for the others. The normalisation upper-cases, strips accents, removes legal-form tokens (SARL, EURL, SPA, SPAS, SPASU, SNC, STE, SOCIETE, EI) and removes every character that is not a letter or a digit.
3. Residual cases go to controlled manual matching. The thesis left this outside the script.

Measured rates:

| Link | Key | Matched | Out of |
|---|---|---|---|
| B1-B2 | label number | 525 | 521 start-up files (the excess comes from duplicated label numbers) |
| B1-B3 | normalised name | 86 | 103 distinct names (83 %); the remainder awaits manual matching |
| B1-B4 | normalised name | 226 | 230 deduplicated firms |
| B1-renewals | normalised name | 63 | 79 renewal files |
| B1-exemptions | normalised name | 13 | 23 firms |

The study base is concentric by design: a complete core of 1,138 units, and enrichments of decreasing coverage. Each analysis runs on the widest perimeter that its question allows.

Differential attrition must be tested: the observable characteristics of matched and unmatched sub-populations are compared [§5.2.5]. The thesis announced the test; PoliSight computes it for every enrichment.

### 4.6 Precautions on the sample [§5.2.5]

- The population is administrative, not a random sample. Self-selection of applicants and selection by the committee bound its meaning: results describe beneficiaries, not entrepreneurship in the country.
- Outcome data may precede the support. Here the financial years (2017-2020) precede most labels (2021-2026): for recent cohorts the financial source documents the state of firms before the label.
- Matched and unmatched sub-populations are compared.
- The partial cohort is treated apart.

---

## 5. Feature engineering and the two analysis spaces

### 5.1 Requirements on variables [§5.4.1]

Each analysis variable must be interpretable, justified by the question, and documented: source, derivation formula, coverage. The dictionary is an exported deliverable (`reference/replication_package/docs/dictionnaire_variables.csv`, 20 variables).

### 5.2 Four blocks [§5.4.2 to §5.4.5, Table 5.3]

Block A. Structure and profile of the unit. Available for almost the whole population; the base of the segmentation.

| Variable | Derivation | Coverage |
|---|---|---|
| Sector family | 32 categories mapped to 9 families, one-hot | about 100 % |
| Region | Provinces aggregated into 6 regions, one-hot; plus an indicator for the capital | 100 % |
| Headcount | log(1+x), robust scaling | 99 % |
| Age at label | Year of label minus year of creation; values below 0 or above 8 set to missing | 98 % |
| Cohort | Year of label, 2021 to 2026; a flag marks the partial year | 100 % |
| Stage of the project | Ordinal 1 to 5 from a closed list (idea, prototype in development, prototype ready, product ready, product on the market) | about 98 % |
| Legal form | Ordinal gradient of formalisation 1 to 4 (sole proprietorship, EURL, SARL, joint-stock forms) | about 99 % |
| Founder gender | Three values, one-hot | about 100 % |

Block B. Intensity of public support received.

| Variable | Derivation | Coverage |
|---|---|---|
| Fund beneficiary | Indicator from the B1-B3 match | 100 % |
| Commitment amount | log(1+x), robust scaling | beneficiaries only |
| Fund's equity share | Numeric, 0 to 0.45, median 0.30 | beneficiaries only |
| Disbursement ratio | Disbursed divided by committed; median 0.80; 19 files at zero | beneficiaries only |
| Exemption request | Indicator from the exemption sheet | 100 %, but only 13 matched firms |

The exemption indicator captures the documented users of the tax instrument, probably a subset of the real ones. The asymmetry of traceability between instruments is itself a finding: the most emblematic instrument leaves the thinnest administrative trace.

Block C. Outcomes and trajectory.

| Variable | Derivation | Coverage |
|---|---|---|
| Label renewal | Indicator from the renewal sheet | 100 % (63 renewals) |
| Documented turnover | Indicator: turnover strictly positive | 100 % (43 cases) |
| Turnover growth | (n minus n-1) divided by n-1, on strictly positive pairs only | 32 cases |
| Value added per employee | Value added divided by headcount, both strictly positive | 38 cases |

Renewal is the first individual longitudinal signal: at the four-year term, the firm still existed, was still eligible, and chose to renew. Two precautions: non-renewal does not mean disappearance (voluntary exit, growth beyond the thresholds, file still under examination), and the signal is readable only for cohorts that have reached their term. It is always crossed with the cohort.

Block D. Availability of information as a variable.

| Variable | Derivation | Coverage |
|---|---|---|
| Present in the financial source | Indicator from the B1-B4 match | 100 % (226 firms) |
| Completeness of the application file | Share of descriptive fields filled in | 525 matched files |

Block D embodies a methodological stance: in a data ecosystem under construction, being documented is itself information. These indicators take part in the segmentation and allow a test of whether statistical visibility is socially and sectorally structured. In the thesis it is: 44 % of one segment is present in the financial source, against 12 to 19 % of the others.

### 5.3 Two nested spaces [§5.4.7, Fig. 5.3]

- Space 1, the full population. Blocks A, B and D, plus the renewal indicator, which is defined for everyone. In the thesis: 1,138 units by 33 columns. This is the support of the segmentation.
- Space 2, the documented sub-population. The units that have outcome data, described by the columns of space 1 plus the outcome variables of block C. In the thesis: 226 units by 35 columns. It serves trajectory analyses and a second anomaly detection.

Outcome variables with very low coverage (below 4 % of the population) stay out of the main segmentation. They describe the segments afterwards and feed space 2.

The second space is not a random subset. PoliSight must report how it differs from the first, on the original variables and by segment, because being documented is socially structured. Results on space 2 are never extrapolated to the population.

The published 33 columns include the "documented turnover" indicator, a block C variable, through an overwritten assignment in the script. See `docs/SPEC.md`, quirk P1.

### 5.4 Missing values in the matrix: neutral value plus availability indicator [§5.4.7]

Distance-based algorithms accept no missing value, and some variables are structurally conditional (fund amounts exist only for beneficiaries) or partially covered (file completeness exists only for three cohorts). After robust standardisation, missing cells are set to zero, which is exactly the median: a neutral position that neither attracts nor repels. The availability information is carried in full by the dedicated indicators (fund beneficiary, presence in the financial source, completeness).

This is not imputation in the usual sense. No value is invented, the median position is neutral by construction, and availability stays observable by the algorithm. In the thesis run, 3,843 cells are neutralised and the two matrices contain no missing value.

### 5.5 Principal components [§4.2.5, §5.4.7]

PCA has two roles: reducing redundancy between correlated variables (headcount, legal form and presence in the financial source partly capture one dimension of size and formalisation; age at label and cohort are mechanically linked), and identifying the structuring axes. The number of components targets 70 to 80 % of explained variance. Segmentation is run both on the standardised variables and on the components, and the agreement of the two partitions is a robustness test.

---

## 6. Segmentation

### 6.1 Why three algorithms [§4.2.2, §4.2.3]

Algorithms are selected on five criteria: fit to the data (moderate size, a few dozen mixed variables), interpretability, control of hyperparameters, complementarity of logic, and a record in comparable applications. Three clusterers of different logic are run in parallel:

- k-means, the reference. Fast, interpretable through centroids. Its known limits (spherical clusters, sensitivity to initialisation) are offset by many k-means++ initialisations and by comparison with the others.
- Ward hierarchical clustering. It does not presuppose the number of groups, its dendrogram shows nested structure, and Ward's criterion shares the variance logic of k-means.
- Gaussian mixtures. They give membership probabilities. In a population with many intermediate profiles, the probability of belonging is information in itself and identifies borderline units whose classification is uncertain.

Agreement between partitions is measured by the adjusted Rand index (ARI). Only segments that are stable across methods and resamples are kept for interpretation.

### 6.2 Choosing k [§6.1.1, Fig. 6.1]

k is not fixed in advance. Three criteria are crossed, for k from 2 to 10 (k-means, 50 k-means++ initialisations for each value):

1. Elbow of the inertia curve.
2. Mean silhouette.
3. Stability under resampling, which is the deciding criterion.

Stability procedure: fit the reference partition on the full sample; draw 30 subsamples of 80 % of the units without replacement; fit k-means on each; reassign every unit of the full sample to the nearest subsample centroid; compute the ARI between the reference partition and each reassigned partition; report mean and standard deviation.

In the thesis, the first two criteria are inconclusive. Inertia decreases smoothly with no clear elbow, and silhouette is highest at k = 2 (0.188) and declines gently (0.124 at k = 5). Such modest values are expected on a matrix that mixes standardised continuous variables with binary indicators, where groups cannot be geometrically compact. Stability decides:

| k | Bootstrap ARI, mean | Standard deviation |
|---|---|---|
| 3 | 0.970 | 0.110 |
| 4 | 0.965 | 0.090 |
| 5 | 0.991 | 0.004 |
| 6 | 0.923 | 0.076 |

At k = 5 the partition is almost invariant to resampling, with a dispersion about twenty times smaller than the alternatives. k = 5 is retained, and the economic interpretability of the groups confirms it.

The full selection table (inertia, silhouette, Davies-Bouldin, Calinski-Harabasz for k = 2 to 10) is `reference/replication_package/aggregate_outputs/ch6_selection_k.csv`.

### 6.3 Triangulation [§6.1.2]

Reported in full, including the ambiguous part.

- k-means against Ward at k = 5: ARI 0.544. In the cross-tabulation, each k-means segment has a majority hierarchical counterpart, and 899 of 1,138 units (79 %) lie on the matched diagonal.
- Gaussian mixture with full covariance: diverges (ARI near zero at k = 3, strong sensitivity to initialisation). This is a classic symptom of over-parameterisation on 33 dimensions with blocks of indicators. Re-specified with diagonal covariance, a documented adjustment, it converges moderately: ARI 0.244 with k-means and 0.277 with Ward.
- Reference partition for interpretation: k-means, corroborated by Ward. The mixture's probabilities remain useful to identify borderline profiles.
- Robustness to representation: k-means on 10 principal components (80 % of variance; 7 components give 70 %) against k-means on the full space: ARI 0.998.

Conclusion of the thesis: the structure does not depend on the main partitioning method or on the representation of the data.

### 6.4 Profiles on the original variables [§6.1.3, Table 6.1]

Segments are characterised by medians and shares computed on the original variables, before standardisation, and named after their distinguishing traits. The published profile table is `reference/replication_package/aggregate_outputs/ch6_profils_segments.csv`.

| Segment | Size | Distinguishing traits measured | Economic reading |
|---|---|---|---|
| S1, Algiers core | 317 (27.9 %) | 100 % in Algiers; median age 1 year; product on the market; limited-liability forms; 2 employees; fund take-up 7.9 % | The "standard" profile of the scheme: young, marketed, formalised, at the centre of the capital's ecosystem |
| S2, individual entrepreneurship | 257 (22.6 %) | Sole proprietorship as median legal form; 85 % outside Algiers; highest share of women founders (13.2 %); lowest fund take-up (4.7 %) | The periphery of the scheme: low formalisation, less access to equity financing. Legal, geographic and financial periphery accumulate in one profile |
| S3, regional marketed firms | 188 (16.5 %) | 0 % in Algiers (North-East 36 %, North-West 26 %, North-Centre 22 %); product on the market; corporate forms; highest fund take-up (11.7 %) | Established firms outside the capital; the fund is proportionally more present there than in Algiers |
| S4, upstream prototyping | 236 (20.7 %) | Median stage: prototype ready (3 of 5); age 1 year; mixed geography (55 % Algiers) | The segment furthest upstream of the market, where support plays out before commercialisation |
| S5, documented incumbents | 140 (12.3 %) | Median age at label 5 years; cohorts 2021-2022; 5 employees; 44 % present in the financial source; highest renewal rate (11.4 %) | Firms established before the scheme, which joined at its launch: larger, more visible statistically, more durable, and probably the least transformed by the support |

Internal quality by segment, measured by silhouette, ranges from 0.088 (S5) to 0.184 (S1). Segments are dense regions with porous borders, not isolated islands. The five profiles are nonetheless mutually exclusive on their defining traits: geography for S1 and S3, legal form for S2, stage for S4, maturity for S5. Each admits an immediate economic description, which satisfies the interpretability criterion.

Segment names in the thesis are the analyst's proposals, pending expert review.

### 6.5 Membership probabilities

The thesis assigns the mixture's probabilities a role (borderline units) without computing an output from them. PoliSight computes them and flags units whose highest membership probability is low, and units on which k-means and Ward disagree. Both feed the rule of use in section 12.4: the overall structure is robust, the assignment of a single unit is not.

---

## 7. Anomaly detection inside segments

### 7.1 Three detectors and a concordance rule [§4.2.4, §6.2.1]

Inside each segment, three detectors of independent logic:

- DBSCAN, density. Points not attached to a dense region are noise. Its difficulty is the choice of its two hyperparameters. The neighbourhood radius is read from the curve of distances to the k-th nearest neighbour, segment by segment: the sorted k-distances are normalised on both axes and the radius is the distance at the point furthest from the diagonal. The minimum number of points is 8, about twice the logarithm of a segment's size.
- Isolation Forest, isolation by random partitioning. 300 trees, contamination bounded at 5 %. The contamination rate is an explicit hypothesis about the expected share of atypical units, and is itself subjected to sensitivity analysis.
- Local Outlier Factor, local density, as a complement. 20 neighbours, contamination 5 %. Used with the caution that its higher false-positive rate requires.

Decision rule: a unit is retained as an anomaly, for interpretation, only if at least two of the three detectors flag it. The rule protects the analysis against the artefacts of one method.

### 7.2 Results in the thesis [§6.2.1, Table 6.2]

49 concordant anomalies, 4.3 % of the population, spread over the five segments, from 2.8 % of the Algiers core to 8.1 % of the upstream segment. The per-segment table, with each segment's radius and the count of each detector, is `reference/replication_package/aggregate_outputs/ch6_anomalies_par_segment.csv`.

Sensitivity band: varying the contamination rate from 3 % to 8 % bounds the total between 33 and 80. The order of magnitude, a few dozen atypical firms, is robust to the setting. PoliSight reports the band with every anomaly count.

### 7.3 A detector that fails is reported as an artefact [§6.2.1]

On segment S4, DBSCAN labels 204 of 236 points as noise. This is not a discovery. The most dispersed segment defeats the density logic, and the radius estimated from its k-distance curve is the smallest of all (1.44). Isolation Forest and LOF are not affected (12 flags each), and the concordance rule does its protective work: 19 cases, confirmed by two methods, are retained in that segment.

The method requires this episode to be reported, not hidden. PoliSight detects the pattern (one detector flagging an implausible share of a segment) and reports it as a method artefact attached to the anomaly findings.

### 7.4 Aggregate profile of the anomalies [§6.2.2]

Anomalies are described as an aggregate profile against the rest of the population, never unit by unit (`reference/replication_package/aggregate_outputs/anomaly_aggregate_profile.csv`).

| Attribute | Concordant anomalies (n = 49) | Rest (n = 1,089) |
|---|---|---|
| Fund equity financing | 57 % | 5 % |
| Label renewal | 33 % | 4 % |
| Present in the financial source | 51 % | 19 % |
| Documented exemption | 8 % | below 1 % |
| Woman founder | 35 % | 11 % |
| Located outside Algiers | 61 % | 48 % |

Statistical reading: in a population where each instrument reaches a minority, it is the accumulation of rare traits that makes a unit isolable.

Evaluative reading: anomaly detection outlines the geography of the intensity of support. A small core of firms accumulates the instruments, an "intensive user" profile that aggregate statistics cannot isolate because each instrument, taken alone, has its own beneficiaries. This core is disproportionately female and regional.

Two questions follow that the data cannot decide. They are put to the experts, not answered:

- Does the accumulation reflect coherent targeting (the best files attract every instrument) or a concentration of resources on a small circle?
- Does the over-representation of women founders among atypical cases indicate successful reinforced support, or only their statistical rarity in a population that is 88 % male?

The contribution of the method is to have made these questions askable.

### 7.5 Second space: exceptional trajectories [§6.2.3]

The same three detectors applied to space 2 as a whole (226 documented units, 35 columns; LOF with 15 neighbours) find 7 concordant anomalies (3.1 %). Their common trait is a median turnover growth of +190 %, against +4 % for the rest of the documented sub-population. They are spread over four segments.

These are the exceptional successes that the protocol assigns to anomaly detection. Their existence shows that the average (+4 %) aggregates incommensurable realities. Because the financial years precede most labels, they are read as dynamics before or around the label, not as effects of the support.

The thesis also quotes the single highest growth value. PoliSight does not output single-unit values (section 12).

### 7.6 An anomaly is not a fault [§5.5.4]

A statistical anomaly can signal an exceptional success, an input error, a rare profile or, possibly, a problematic use of the scheme. The method forbids any individual qualification. Anomalies are aggregate attention points handed to expert interpretation, not designations: unsupervised learning describes structures, it does not investigate files.

---

## 8. Dynamics by cohort

### 8.1 Composition of entry cohorts by segment [§6.2.5, Fig. 6.4]

Each entry cohort is decomposed by segment (`reference/replication_package/aggregate_outputs/cohort_composition_by_segment_pct.csv`).

| Cohort | S1 | S2 | S3 | S4 | S5 |
|---|---|---|---|---|---|
| 2021 | 25.3 | 20.0 | 11.3 | 20.0 | 23.3 |
| 2022 | 26.8 | 29.3 | 15.6 | 18.0 | 10.2 |
| 2023 | 26.0 | 23.2 | 18.2 | 22.1 | 10.5 |
| 2024 | 32.2 | 19.5 | 16.7 | 26.4 | 5.2 |
| 2025 | 30.5 | 21.9 | 20.9 | 19.3 | 7.5 |
| 2026 (partial) | 28.9 | 22.2 | 22.2 | 18.9 | 7.8 |

Two readings in the thesis:

- Stock against flow. The stock of firms that existed before the scheme was labelled massively at its opening, then dried up: S5 is 23.3 % of the 2021 cohort, 10.2 % in 2022, then 5 to 8 %. The first cohort is not representative of the steady state. Any evaluation that takes it as reference overestimates the maturity of beneficiaries.
- Territorial diffusion. The share of S3 doubles, from 11.3 % to 22.2 %, while the Algiers core stays between 26 and 32 %. The stable overall share of Algiers (52 %) concealed an internal recomposition: regional growth came at the expense of the incumbents, not of the core.

### 8.2 Renewal as a survival signal [§5.2.3, §5.4.4]

Renewals come almost entirely from the first cohort, consistent with a four-year label granted in 2021 reaching its term around 2025. Related to its cohort, renewal concerns a little under a fifth of the firms labelled in 2021. This proportion is not a survival rate (a firm can survive without renewing, and files may be under examination), but it is the first individual longitudinal signal. It is read by cohort, only for cohorts that have reached their term.

### 8.3 Vocabulary

The data are cross-sectional. "Trends" are differences of composition between cohorts, not followed trajectories [§6.3.4, §7.3.3]. PoliSight uses "composition", "share" and "differs between cohorts", and reserves "trajectory" for the comparison of successive runs on updated registries.

Note for implementers: in the thesis, the cohort is one of the variables of the segmentation space, so the composition of cohorts by segment is partly built in. `docs/SPEC.md`, quirk P7, describes the diagnostic that PoliSight adds.

---

## 9. Free text

### 9.1 Topic model [§6.2.6]

Latent Dirichlet Allocation with 7 topics on the 1,136 project descriptions. Preparation: lower-casing, accent stripping, removal of every character that is not a letter, a dedicated French stop-word list that includes the generic vocabulary of the ecosystem (solution, platform, application, startup, project, service, product and similar), terms present in at least 8 documents and at most 40 % of the corpus, unigrams and bigrams. The vocabulary has 783 terms. Each document receives its dominant topic, and dominant-topic shares are tabulated by cohort.

Top terms of each topic: `reference/replication_package/aggregate_outputs/ch6_lda_termes.csv`.

### 9.2 Results [Table 6.3]

| Topic | Most probable terms | Share 2021 | Share 2025-26 | Reading |
|---|---|---|---|---|
| T1, digital services and management | ligne, santé, gestion, mobile, paiement, professionnels, web | 30 % | 28 % | The stable base of the corpus: general online services |
| T2, descriptions in English | and, the, platform, for, with | 5 % | 10 % | A linguistic cluster: projects with an internationalised presentation |
| T3, training and edtech | formation, technologie, learning, cours, qualité | 16 % | 11 % | Edtech, in slight relative decline |
| T4, AI and real-time systems | temps réel, intelligence artificielle, système, réseau | 11 % | 25 % | The fastest-growing topic: a shift towards AI in recent cohorts |
| T5, logistics and commerce | transport, livraison, commerce, distribution, client | 10 % | 5 % | Delivery and marketplaces, in relative decline |
| T6 and T7, residual | label, données, sarl / com, app, site, plateforme | 27 % | 22 % | Administrative and generic web vocabulary, to be consolidated by expert reading |

### 9.3 Comparison with the official nomenclature

The technological content of projects changes faster than their official sector composition, which is stable over six cohorts. The 32-category nomenclature has no category on the scale of the AI phenomenon; only free text reveals it. PoliSight therefore sets topic shares by cohort next to the shares of the official categories over the same cohorts.

### 9.4 Language first

Topic T2 is simply "descriptions written in English". The thesis discovered it as a topic. A language is not a theme, and a topic model that spends one topic on it has one fewer for content. PoliSight detects the language of each document before modelling, reports the share of each language by cohort as its own finding, and models each language with enough documents separately or with language-specific stop words.

### 9.5 Limits of the text strand [§6.2.6, §7.3.3]

A short corpus (median 53 words), a quarter of the corpus in residual topics, a number of topics that was not optimised by topic coherence, self-declared descriptions sometimes filled with web addresses. The shift towards AI is clear and robust to a direct reading of the terms; fine topics and their secondary movements are indicative, not conclusive. URLs, e-mail addresses and phone numbers are removed before modelling in PoliSight (the thesis script did not remove them, and "https" and "com" appear among its top terms).

---

## 10. Projection

PCA and UMAP (30 neighbours, minimum distance 0.15) project the population in two dimensions [§4.2.5, §6.2.4, Fig. 6.2, Fig. 6.3]. The first two principal components carry 35 % of the variance.

Projections serve inspection and communication only. They let the analyst check visually that the segmentation is coherent and let experts explore it. No conclusion rests on a projection alone, and PoliSight attaches no finding to one. In the thesis, the UMAP view shows that the 49 anomalies do not form a separate cluster but lie at the inner margins of each segment: atypical members of normal groups, not a hidden sixth group. That observation is a description of the figure; the finding rests on the detection.

---

## 11. The validation loop

### 11.1 Four filters [§4.3.5, Fig. 4.3]

Candidate structures (segments, anomalies, topics) go through four filters. No result is retained without having passed all four. Any non-conformity sends the analyst back to the settings of phases 3 and 4, or to the variables.

| # | Filter | Question | Evidence in the thesis | Outcome when it fails |
|---|---|---|---|---|
| 1 | Internal statistical validity | Do the indices, taken together, support the structure? | Silhouette, Davies-Bouldin, Calinski-Harabasz, inertia; crossed indices; agreement between methods (ARI) | Return to parameters |
| 2 | Robustness | Does the structure survive resampling and changes of parameters? | Bootstrap stability; sensitivity to contamination; robustness on principal components | Return to parameters; the structure is not reported |
| 3 | Interpretability | Can the structure be described on the original variables in terms a decision-maker understands? | Profiles on original variables; mutually exclusive defining traits | Return to parameters or variables |
| 4 | Expert review | Do people who know the programme recognise the structure and accept its reading? | Programme managers, economists, ecosystem actors, on anonymised aggregate material, under a confidentiality agreement | Return to parameters or variables; names and readings amended |

### 11.2 What a filter decides

- Filter 1 is not a threshold on one index. Modest silhouettes do not disqualify a partition that is stable and interpretable; the thesis keeps a partition whose silhouette is 0.124. The filter fails when no index and no cross-method agreement supports the structure.
- Filter 2 is the hard gate. An unstable structure supports no recommendation.
- Filter 3 needs a human judgement, prepared by computed evidence: which original variables separate a segment from the rest, and by how much.
- Filter 4 is recorded with who reviewed, when, and what was changed. Until it is done, names and readings are analyst interpretations and are labelled as such.

### 11.3 Status in the thesis

Three filters were applied. The fourth had not been conducted when the thesis was written: segment names, the reading of the fund's territorial paradox and the interpretation of the intensive-user core are analyst interpretations [§6.3.3, §7.3.4]. The later article reports that the fourth filter was then applied in structured sessions with the scheme's managers, which confirmed the segments, the intensive-user core and the latent themes and led to minor amendments of segment names. See open question Q5 in `docs/SPEC.md`.

---

## 12. Data protection

Protection is code that runs, not a statement of intent [§5.5.3]. The source files are not anonymous: they hold names, first names, e-mail addresses and phone numbers for almost all records, and national identification numbers for 370 of them. Two regimes apply together: personal data (founders) and business data (firms).

### 12.1 Legal frame [§5.5.2]

Algerian Law 18-07 of 10 June 2018 on the protection of natural persons in the processing of personal data, supervised by the national authority (ANPDP). Its principles: lawfulness and fairness, specified purpose, proportionality and minimisation, accuracy, limited retention, security. To these are added the conditions under which the bodies made the data available: no redistribution of the source files, no other use, and publication of aggregate results only, which allow the identification of neither a person nor a firm.

PoliSight implements these rules as a configurable profile so that another jurisdiction can set its own thresholds and retention rules.

### 12.2 Six risks and their measures [Table 5.4]

| Risk | Observation on the data | Measure |
|---|---|---|
| Direct identification of natural persons | Names, first names, e-mails and phones filled in for almost all 1,138 entries; 370 national identification numbers | Pseudonymisation at ingestion: random study identifier; correspondence table encrypted and kept apart |
| Processing of sensitive national identifiers | State identifiers present in the registry and useless for the analysis | Minimisation: outright removal of columns outside the analytic perimeter (national number, e-mail, phone, address) |
| Indirect re-identification by crossing quasi-identifiers | 226 province-by-sector cells contain a single firm; 12 provinces have one or two women founders | Aggregation into sector families and regions; minimum cell rule: no crossed result published on fewer than 5 units |
| Disclosure of confidential economic information | Individual commitment amounts, equity shares and turnovers | Reporting as distributions, medians and intervals; no individual amount |
| Stigmatisation of firms through anomaly detection | Detected atypical cases could be matched with real firms | Anomalies described by anonymised type profile; expert review under a confidentiality agreement |
| Retention and security of source files | Office files sent by the bodies, easy to duplicate | Encrypted local storage, restricted access, destruction of working copies at the end of the work |

### 12.3 Three structuring measures [§5.5.3]

Minimisation and pseudonymisation at ingestion. Identifying columns with no analytic use are discarded by whitelist: only explicitly justified variables are kept (in the thesis, 85 columns become 37). Identifiers needed for linkage are replaced, as soon as the matches are made, by a random study identifier. The correspondence table, needed for manual verification, is kept encrypted and apart, then destroyed at the end of the work.

Protection against indirect re-identification. Anonymisation is more than deleting names. Fine categories are aggregated in every crossed output, and a minimum cell size applies: no crossed result on fewer than five units. In a cell of one, "the fintech start-up of such province" is a name. The rule applies with particular care to anomalies.

Material security. Source files and correspondence table on an encrypted medium with restricted access; versioned code that contains no data, so that the method can be published without the data.

### 12.4 Ethics of use [§5.5.4, §6.3.4, §7.1.2]

- Representation bias. The data reflect the population that reached the scheme, with its documented imbalances (52 % in Algiers, 11.5 % women founders). A segmentation taken literally would reproduce them and, if used for targeting, could amplify them: concentrating resources on profiles "that succeed" means, in an unequal ecosystem, concentrating on the capital and on male entrepreneurship. Gender and territory are therefore treated as equity dimensions to examine, not as mere predictors, and any targeting recommendation states its distributive incidence.
- Anomalies are not accusations (section 7.6).
- Segments are steering lenses, not counters. About a fifth of the units change group with the method, so the assignment of a given unit is less reliable than the overall structure. Segments must never become rigid administrative categories or a basis for rights. What may be differentiated is the offer of support and the pathways, according to the profile observed during support, never rights attached to an algorithmic category.

---

## 13. From findings to text: formats and worked examples

The thesis moves from results to text in four steps, each with its own format. PoliSight reproduces the formats, and its LLM layer drafts text in them from validated findings.

### 13.1 A finding

A finding is a structure that has passed the validation loop, stated with its evidence. Its parts:

- a statement on the original variables;
- the statistics that support it, each with its sample size;
- its robustness measures (stability, agreement between methods, sensitivity band);
- the status of each of the four filters;
- the evaluation function or functions it serves;
- its limits;
- for exposure and targeting findings, its incidence on the equity dimensions.

The five families of findings in the thesis [§6.3.1]: stable segments; asymmetries of exposure to the instruments between segments; concordant anomalies and their aggregate profile; exceptional trajectories in the documented space; cohort dynamics and latent themes.

### 13.2 Aggregate view against structural view [Table 6.4]

Each finding is set against what the aggregate statistics in use showed. The reading criterion is differential informative value: was this knowledge accessible to the aggregate statistics available? Every row stays descriptive, not causal.

| Empirical result | What aggregate statistics showed | What the structure reveals | Hypothesis |
|---|---|---|---|
| Five stable segments (bootstrap ARI 0.991) that can be described in economic terms | A population treated as a block: "1,138 labelled start-ups", overall averages | Five distinct logics (Algiers core, individual, regional, upstream, incumbents) with mutually exclusive traits | H1 |
| Asymmetries of exposure to the instruments between segments | An overall fund take-up of about 8 %; a raw concentration in Algiers (52 %) | The fund is proportionally more present in the regions (S3: 11.7 %) than in Algiers (7.9 %); the individual, more female periphery (S2) is the least financed (4.7 %) | H1 |
| 49 concordant anomalies: rare accumulation of instruments, over-representation of women | Instruments counted separately (participations, exemptions, renewals) | A core of "intensive users" accumulating supports, invisible instrument by instrument | H1 |
| 7 exceptional trajectories (median growth +190 %) | An overall median growth of +4 % to +20 % depending on the perimeter | Outstanding successes that the average made invisible | H1 |
| Cohort dynamics: extinction of the incumbents, doubling of the regionals, shift towards AI | A stable share of Algiers (52 %); a sector nomenclature without an AI category | An internal recomposition (S3: 11 to 22 %), a 2021 stock effect, a thematic shift (AI: 11 to 25 %) read in the text | H1 |
| A method run on administrative data alone, on an ordinary workstation, with a reproducible pipeline | A recognised evaluation deficit: volume indicators, no disaggregated analysis | A working complementary toolset: segmentation for targeting, anomalies for vigilance, cohorts for steering, without causality | H2 |

Two qualifications always accompany the contrast [§6.3.2]. "Invisible to classical methods" means invisible to the aggregate statistics actually available and practised: a statistician with the microdata and the right hypotheses could have built some of these crossings, and the contribution of the exploration is to bring out the relevant crossings without having to postulate them. And the structures are descriptive: they establish differences of exposure and composition, not causal effects.

### 13.3 From finding to implication [§7.1, Table 7.1]

An implication states what a finding means for the policy. Its status is fixed before any is stated: implications are orientations informed by the data. They identify where to look, what to differentiate and what to instrument. They do not prescribe what "would work", which belongs to counterfactual methods and to expert validation [§7.1.1].

| Empirical finding | Implication for the policy | Instruments concerned |
|---|---|---|
| Five segments with distinct needs; median age at label 1 year; 38 % labelled in their year of creation | Move from a uniform label to support pathways differentiated by profile, without creating rigid administrative categories | Label, incubation, support services |
| S4 "upstream prototyping" (21 %): the only segment before commercialisation | Concentrate technical support and pre-seed financing on this segment, whose trajectory will test the efficacy of early support | Incubators, seed financing |
| S2 "individual entrepreneurship" (23 %): accumulated legal, geographic and financial periphery; fund take-up 4.7 % | Lift the formalisation barrier: legal support for incorporation, a condition of access to equity | Fund, legal support, regional offices |
| S3 "regional marketed firms": highest fund take-up (11.7 %); share doubled between cohorts (11 to 22 %) | Consolidate the territorial diffusion under way: the regional relay exists, is growing and responds to financing | Fund, regional branches, provincial incubators |
| 49 anomalies: rare accumulation of instruments in a small core (fund 57 %, renewal 33 %, women founders 35 %) | Make the doctrine on the accumulation of aid explicit: coherent targeting or concentration? Examine the core with the managers | Governance across instruments |
| 7 exceptional trajectories (median growth +190 %), invisible in the average (+4 %) | Document the outstanding successes by case study, to draw selection and support criteria from them | Fund, label committee |
| 2021 stock effect: 23 % incumbents; renewal concentrated in that cohort | Do not calibrate the scheme on the 2021 cohort; instrument renewal as a survival indicator for later cohorts | Steering, ministry statistics |
| Thematic shift towards AI (11 to 25 % of the corpus), absent from the sector nomenclature | Update the nomenclature and calibrate thematic funds on the real content of projects, read in the texts | Nomenclature, thematic funds |

The four families of implications [§7.1.2 to §7.1.5]:

1. From uniform to differentiated support. The scheme treats a heterogeneous population as homogeneous. For S4 the need is not fiscal (a firm without turnover gains little from exemptions on turnover) but technical and seed-stage. For S2 the barrier is formalisation: the fund cannot take a stake in a firm that has no capital, so access to the financial instrument passes through incorporation, and increasing the fund's envelope would change nothing. For S3 the implication is consolidation.
2. Equity of access and a doctrine on accumulation. The scheme is neutral in law and produces differentiated access in fact. The relevant variable is not gender in itself but the legal form statistically associated with it, which points action towards formalisation, not quotas. For the intensive-user core, the implication is not to decide but to institute the question: examine periodically, with the grid of segments, who accumulates what.
3. Steering over time. Separate the initial stock from the current flow in every target and report; instrument renewal as a survival indicator by cohort; read the real content of projects.
4. The information system as a policy. Data quality directly conditions the capacity to evaluate; the asymmetry of traceability makes parts of the policy impossible to evaluate; a clean registry is enough to produce fine, re-runnable knowledge at almost no marginal cost.

### 13.4 From implication to recommendation [§7.4, Fig. 7.1]

A recommendation turns implications into an agenda: what can be done, in which order, on which conditions. Three criteria rank them [§7.4.1]:

- cost and legal feasibility: what can be done under existing law and with existing means comes before what needs a text or a budget;
- dependencies: some recommendations condition others;
- robustness of the underlying finding: the short horizon rests only on findings that the limits leave intact (section 14.3).

Three horizons:

Horizon 1, short term: see better with what exists. Almost no cost, existing law, existing data.

| Recommendation | Content | Rests on |
|---|---|---|
| Instrument renewal | Survival indicator by cohort, published at each four-year term, decomposed into renewed, exited by growth, exited by disappearance, under examination | Renewal signal; 2021 stock effect |
| Separate stock and flow | Official reports separate the 2021 cohort (initial stock) from the steady state | Cohort composition |
| Report by segment | Dashboards disaggregated by profile: who is labelled, financed, renewed, under the minimum cell rule of 5 | Five segments; exposure asymmetries |
| Examine the accumulation core | Joint review of the 49 atypical profiles with the managers, under confidentiality | Anomaly profile |
| Document the 7 trajectories | Case studies of hyper-growth as material for the committees | Exceptional trajectories |

Horizon 2, medium term: differentiate and make explicit. Adjustments of instruments and doctrine, without legislative overhaul.

| Recommendation | Content | Depends on |
|---|---|---|
| Differentiated pathways | Technical support and pre-seed for the upstream profile (S4); legal and accounting support for formalisation for the individual profile (S2); consolidation of regional relays (S3) | Reporting by segment; expert validation of the segments |
| Doctrine on the accumulation of aid | Rules of compatibility and articulation between fund financing, exemptions and renewal | The review of the accumulation core |
| Update the nomenclature | Add emerging categories, AI first; institute routine reading of free text | Topic findings |
| Calibrate thematic funds | Allocation informed by the real content of projects | Updated nomenclature |

Horizon 3, structural: build the capacity to evaluate. It conditions the durability of the others.

| Recommendation | Content |
|---|---|
| Quality at the source | Input controls, closed reference lists, documented data schema, one identifier across instruments |
| Fiscal and social linkage | Connect the registry to recent fiscal years and to social data |
| Institutionalise tooled evaluation | An analysis unit running the pipeline at each update of the registry, with a standing expert validation loop |
| Prepare impact evaluation | The registry by cohort, the unsuccessful applications (natural candidates for comparison) and the segmentation (support for stratified comparisons) are the materials of a future counterfactual design |

Four conditions cut across the horizons [§7.4.5]:

1. Segments are not turned into statuses.
2. Distributive vigilance: any targeting states its incidence on gender and territory. Differentiating pathways in favour of "promising" profiles without a safeguard would reinforce the male Algiers core.
3. Data protection applies to institutionalised evaluation as it did to the research: pseudonymisation, minimum cells, type profiles.
4. Human capacity: the tooling is light, but it supposes data-analysis competence inside the administration.

The fields that each recommendation carries in PoliSight follow from this: horizon; responsible actor; the findings it rests on; cost and legal feasibility; dependencies; robustness of the underlying finding; incidence on the equity dimensions; and its status as an informed orientation, not a prescription.

### 13.5 The limits register [§7.3, Table 7.3]

Limits are stated when they arise and then consolidated. Each row gives the nature of the limit, its exact incidence on the results (which conclusions it weakens, which it leaves intact), and the mitigation adopted or the extension required.

A. Limits of the data

| Limit | Incidence on the results | Mitigation adopted or extension required |
|---|---|---|
| Self-declared administrative data (sector, stage, headcount) | Segments also reflect declarations, not only realities | Cross-checks between sources; prudent reading; expert validation |
| Time lag of the financial source (fiscal years 2017-2020 against labels 2021-2026) | Outcome variables can be interpreted for old cohorts only | Explicit restriction of the perimeter (space 2); access to recent fiscal years to be negotiated |
| Unequal statistical visibility (44 % of incumbents in the financial source, 12-19 % elsewhere) | Space 2 over-represents formalised firms: documented selection bias | Availability indicators (block D); comparison of matched and unmatched units |
| Residual approximate matches (about 20 fund names not linked) | Marginal uncertainty on support variables (86 to 108 depending on the perimeter; one to two points on take-up by segment) | Controlled manual matching, outside the pipeline |

B. Limits of the method

| Limit | Incidence on the results | Mitigation adopted or extension required |
|---|---|---|
| Modest geometric quality of the partition (silhouettes 0.09-0.18; about 20 % of units sensitive to the method) | Individual assignment is less reliable than the overall structure | Use as steering lenses, never as administrative categories; mixture probabilities for borderline profiles |
| Sensitivity to the analyst's choices (variables, sector families, detection parameters) | Other reasonable choices would produce neighbouring, not identical, structures | Full transparency (journal, code); sensitivity grids; robustness on principal components |
| Cross-sectional data: "trends" are composition effects between cohorts | No individual trajectory is followed; renewal is the only longitudinal signal | Reading stated as composition; longitudinal follow-up of cohorts to be instituted |
| Text strand of bounded scope (short corpus, about 25 % residual topics) | Fine topics and their evolution are indicative, not conclusive | Consolidation by expert reading; enriched corpus (full files) later |

C. Limits of scope

| Limit | Incidence on the results | Mitigation adopted or extension required |
|---|---|---|
| No counterfactual: no causality established | The study describes exposure to the scheme, not its effects | Articulation with causal inference methods, as an extension |
| Expert validation not yet conducted | Segment names and readings of anomalies are analyst interpretations | Validation protocol ready (materials, confidentiality) |
| Single case (one scheme, one country, one time window) | Analytic generalisation only: the method travels, the numbers do not | Replication on comparable schemes |

### 13.6 Questions for experts

When the data cannot decide between two readings, the method formulates the question and hands it to the experts. Examples from the thesis:

- Intensive-user core: coherent targeting, or concentration on a small circle? [§6.2.2, §7.1.3]
- Women founders among atypical cases: successful reinforced support, or statistical rarity? [§6.2.2]
- Fund more present in the regions than in Algiers: a deliberate rebalancing policy, or involuntary? If deliberate, it works and should be made explicit; if not, it informs the investment doctrine. [§6.1.3, §7.1.3]
- Descriptions in English, whose share doubles: internationalisation of presentations, or new writing practices? [§6.2.6]
- Upstream segment: could it include firms that under-declare their stage? [§7.3.2]
- Duplicated label numbers: legitimate re-labelling, input error or true duplicate? [§5.3.2]

---

## 14. What the method cannot do

### 14.1 No causal effect [§6.3.3, §7.3.4]

The absence of a counterfactual is the cardinal limit. Nothing in the method establishes what would have become of the units without the programme, or what the programme caused. The method describes exposure to support and the structure of beneficiaries. This limit weakens none of the findings, because none is stated causally, but it strictly bounds what can be concluded about the efficacy of the policy.

Wording rules that follow, and that PoliSight enforces in templates and in generated text:

- Say "the take-up rate is 11.7 % in segment S3 and 4.7 % in S2". Do not say the scheme "favours", "causes", "leads to", "improves" or "has an impact on".
- Say "firms in the documented space that were flagged as atypical have a median growth of +190 %". Do not say the support "produced" that growth.
- Say "the share of S5 differs between the 2021 cohort and later ones". Do not say firms "moved" between segments.

### 14.2 What it prepares [§7.4.4, General conclusion §4]

Exploration prepares the ground for confirmation. The segmentation provides stratification, the cohorts provide the calendar, and unsuccessful or pending applications provide a comparison pool. These are the ingredients of a matched, stratified impact design. PoliSight implements this as a separate, clearly labelled module whose outputs never mix with the exploratory findings.

### 14.3 What resists the limits [§7.3.5]

The thesis states symmetrically what the limits leave intact. Short-horizon recommendations rest only on these:

- the existence and profile of the five segments (established by stability, triangulation and robustness of representation);
- the asymmetries of exposure to the instruments (computed on linkage indicators, the most reliable part of the data);
- the 2021 stock effect and the recomposition of cohorts (carried by the most solid variable of the registry, the year of label);
- the aggregate profile of the anomalies (robust to the sensitivity of the settings);
- the methodological lessons, which do not depend on the perfection of the data.

### 14.4 Conditions for transfer

From the thesis and the article: the method needs a registry that covers the full beneficiary population and not a sample, at least one instrument whose take-up varies between beneficiaries, and some categorical or free-text information recorded at entry. It adds most where outcomes are not yet observable, where official categories were fixed at the design of the programme, and where separate bodies manage instruments with separate lists. Its principal risk is institutional, not technical: discovered segments can harden into administrative categories.

---

## 15. Parameter reference

Defaults of the thesis scripts. PoliSight's defaults are these values; each is a parameter of the study pack or the run configuration and is recorded in the run registry.

| Stage | Parameter | Value | Rationale | Source |
|---|---|---|---|---|
| All | Random seed | 42 | Reproducibility of every non-deterministic step | all scripts |
| Preparation | Scaling | (x minus median) divided by interquartile range; IQR of 0 replaced by 1 | Preserves extremes without letting them dominate | `pipeline_pretraitement.py`, `matrices()` |
| Preparation | Log transform | log(1+x) for headcount and commitment amount, before scaling | Monetary and headcount scales | same |
| Preparation | Missing cells | 0 after scaling (the median), with availability indicators | §5.4.7 | same |
| Preparation | Categorical encoding | One-hot; a missing category gives a row of zeros | §5.3.2 step 6 | same |
| Preparation | Age bounds | [0, 8] years, outside set to missing | Regulatory eligibility criterion | `nettoyer_b1()` |
| Preparation | Name normalisation | Upper case, NFKD accent stripping, legal-form tokens removed, non-alphanumerics removed | §5.2.3 | `normaliser_nom()` |
| Preparation | Deduplication of the financial source | Sort by fiscal year with missing first, keep last per normalised name | Keep the last available year | `charger_b4()` |
| Segmentation | k range | 2 to 10 | §6.1.1 | `ch6_segmentation.py` |
| Segmentation | k-means | k-means++, `n_init` 50, seed 42 | High number of initialisations offsets sensitivity | same |
| Segmentation | Hierarchical | Ward linkage | Shares the variance logic of k-means | same |
| Segmentation | Gaussian mixture | Full covariance, `n_init` 5 (diverges); diagonal covariance, `n_init` 10 (retained) | Over-parameterisation on indicator blocks | `ch6_segmentation.py`, `ch6_profils.py` |
| Segmentation | Internal indices | Inertia, silhouette, Davies-Bouldin, Calinski-Harabasz | Crossed indices | `ch6_segmentation.py` |
| Segmentation | Stability | 30 subsamples of 80 % without replacement; k-means `n_init` 20, seed equal to the subsample number; nearest-centroid reassignment of the full sample; ARI against the reference | Deciding criterion | `stabilite()` |
| Segmentation | Candidate k for triangulation and stability | 3, 4, 5, 6 | §6.1.1 | same |
| Segmentation | PCA robustness | Smallest number of components reaching 80 % of variance (10 in the thesis); k-means `n_init` 50 | 70-80 % target | `ch6_profils.py` |
| Anomalies | Scope | Inside each segment of space 1; whole of space 2 | Compare like with like | `ch6_anomalies.py`, `ch6_tendances.py` |
| Anomalies | DBSCAN | `min_samples` 8; radius = k-distance (k = 8, the point itself included) at the point furthest from the diagonal of the normalised sorted curve | About twice log(n) of a segment; systematic radius | `eps_coude()` |
| Anomalies | Isolation Forest | 300 trees, contamination 0.05, seed 42 | Bounded contamination | same |
| Anomalies | LOF | 20 neighbours in space 1, 15 in space 2; contamination 0.05 | Complement | same |
| Anomalies | Concordance | At least 2 of 3 detectors | Protection against artefacts | same |
| Anomalies | Sensitivity | Contamination 0.03, 0.05, 0.08, applied to both Isolation Forest and LOF; DBSCAN unchanged | §6.2.1 | same |
| Projection | UMAP | 30 neighbours, minimum distance 0.15, seed 42 | §6.2.4 | `ch6_tendances.py` |
| Text | Cleaning | Lower case, NFKD accent stripping, non-letters replaced by spaces | §6.2.6 | same |
| Text | Vectoriser | Counts; custom stop-word list; `min_df` 8; `max_df` 0.4; unigrams and bigrams | §6.2.6 | same |
| Text | LDA | 7 topics, batch learning, 60 iterations, seed 42; dominant topic by highest probability | §6.2.6 | same |
| Disclosure | Minimum cell | 5 | Usual threshold of public statistics | §5.5.3 |

Library versions: the package states lower bounds only (`pandas>=2.0`, `numpy>=1.24`, `scikit-learn>=1.3`, `scipy>=1.10`, `matplotlib>=3.7`, `umap-learn>=0.5`, `openpyxl>=3.1`). The exact versions that produced the published numbers are not recorded. See open question Q13 in `docs/SPEC.md`.

---

## 16. Glossary of the Algerian case

| Term | Meaning |
|---|---|
| Label | The "start-up" status granted by a national committee to firms meeting age, size and innovation criteria, for a renewable four-year term. It conditions tax exemptions, access to the public fund and support services. |
| ASF | Algerian Startup Fund, a public fund taking minority equity stakes (median 30 %, observed maximum 45 %). |
| Wilaya | Province. 58 in the country; aggregated into six regions for analysis: Algiers, North-Centre, North-West, North-East, High Plateaus, South. |
| NIN, NIF | National identification number of a person; tax identification number of a firm. Direct identifiers. |
| Forms EURL, SARL, SPA, SPAS, SPASU | Single-member limited company, limited company, and joint-stock forms. With sole proprietorship they form the gradient of formalisation 1 to 4. |
| B1 to B4 | The four sources (section 4.1). |
| Space 1, space 2 | The full-population matrix and the documented sub-population matrix (section 5.3). |
| S1 to S5 | The five segments (section 6.4). |
| T1 to T7 | The seven topics (section 9.2). |
| Startup Act family | Schemes built on a state-administered status that conditions a bundle of advantages: Italy (2012), Tunisia (2018), Algeria (2020). The thesis compares its findings with them: metropolitan concentration, young entrants, launch-period stock effect and the gender gap recur across the family [§7.2]. |
