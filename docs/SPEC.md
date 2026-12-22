# PoliSight specification

Status: draft for review, session 1. No product code exists yet. Milestone 1 starts when this document is approved.

Companion documents: `docs/PROJECT_BRIEF.md` (scope), `docs/METHOD.md` (the method and its rationale), `reference/published_values.yaml` (replication targets), `reference/gold/dz_startup_label.gold.yaml` (LLM evaluation gold file).

Contents

1. Attachment check
2. Scope and non-goals
3. Traceability matrix
4. Architecture
5. Schemas
6. Quirks and ambiguities in the thesis scripts
7. Replication mode and product mode
8. Data protection and disclosure control
9. Local LLM layer
10. Verification
11. Milestones and acceptance
12. Technical defaults: what I would change
13. Open questions

---

## 1. Attachment check

| # | Expected (brief) | Received | Status |
|---|---|---|---|
| 1 | Replication package (zip) | `replication_package.zip`, 22 files: 5 scripts, 4 documentation files, 6 aggregate outputs, 4 figures, README, LICENSE, requirements | Complete, readable, committed unchanged under `reference/replication_package/` |
| 2 | Thesis manuscript | `These_COMPLETE_apprentissage_non_supervise.docx` | Complete, readable. Chapters 4 to 7 and the general conclusion read in full. Not committed |
| 3 | English article | `PolicySociety_Manuscript_anonymous_v2.pdf`, 25 pages | Readable. Not committed |
| 4 | Figures and tables that encode the logic | Present as 25 images embedded in the thesis: Fig. 4.1, 4.2, 4.3, 4.5, Tables 5.4, 6.4, 7.1, 7.3 and Fig. 7.1 all read. `figures_policyandsociety.zip` holds the four article figures (PNG and PDF), the same four as in the package | Complete. Not committed, except the four PNG that are part of the public package |
| 5 | Header-only templates of the four source files | 8 workbooks, 5 unique after removing 3 duplicates, plus a manifest | Defective: every sheet is empty. They give sheet names only, no header cells. Committed under `reference/schemas/` with a README. See Q1 |

Nothing blocks session 1. Item 5 affects milestone 1 (the synthetic generator), not this specification.

---

## 2. Scope and non-goals

PoliSight is an on-premise toolbox for evaluating a public policy before, during and after implementation. From a declared policy and declared data it says which evaluation questions can be answered and with which design; it produces descriptive findings, impact findings, simulations and cost results that passed four validation filters; it draws on documents and qualitative material; and a local LLM drafts text from validated results. Phase 1 is specified in this document, phase 2 in `docs/SPEC_PHASE2.md`.

Non-goals, stated so that no later session drifts:

- PoliSight reports an effect only as an impact finding (`docs/SPEC_PHASE2.md`, section 5): a registered design, a stated estimand, assumptions, diagnostics and uncertainty, and a reviewer's acceptance. It presents no other output as a causal effect, and it does not choose a design that the advisor's table finds not feasible.
- It does not score, rank or label individual units. No output names a unit as fraudulent, failing or eligible.
- It does not turn segments into categories with rights attached.
- It sends nothing outside the organisation's network: no hosted LLM, no telemetry, no CDN, no runtime download.
- It never stores real data in the repository, and the development environment never reads them.

---

## 3. Traceability matrix

Each requirement has an identifier, the thesis section or brief section it comes from, the module that implements it, and the test that proves it. Test names are the ones milestone work must create; `M` is the milestone that delivers the row.

### 3.1 Principles

| Id | Source | Requirement | Module | Test | M |
|---|---|---|---|---|---|
| PR-1 | §4.1.5 transparency | Every transformation is journaled with step, source, counts before and after, and parameters | `core.journal` | `test_journal_covers_every_step` | 1 |
| PR-2 | §4.1.5, §4.4.4 | Run registry: data hash, configuration hash, code version, seed, library versions, for every run | `core.registry` | `test_run_registry_complete` | 1 |
| PR-3 | §4.1.5 triangulation | A finding carries at least two independent methods or indices | `validation.filters` | `test_finding_requires_triangulation` | 2 |
| PR-4 | §4.1.5 robustness | Stability and sensitivity are computed for every structure; a structure under the stability threshold cannot become a finding | `validation.filters` | `test_unstable_structure_not_reported` | 2 |
| PR-5 | §4.1.5 interpretability | Every structure is profiled on original variables; a segment with no distinguishing trait fails | `analysis.profiles`, `validation.filters` | `test_interpretability_filter` | 2 |
| PR-6 | §4.1.5, §7.1.1 prudence | Templates, UI strings, reports and LLM text contain no causal wording | `llm.lint`, `reports` | `test_no_causal_wording_in_templates`, `test_linter_catches_causal_sentence` | 3, 4 |
| PR-7 | §4.1.6 fidelity | Rejected and artefact structures are kept and reported with their reason | `findings.store` | `test_rejected_structures_retained` | 2 |

### 3.2 Data preparation

| Id | Source | Requirement | Module | Test | M |
|---|---|---|---|---|---|
| DP-1 | §5.3.1 | Source audit before any transformation: checkpoints written to an audit table | `prep.audit` | `test_audit_checkpoints` | 1 |
| DP-2 | §5.3.2 step 1 | Restructuring: purge unnamed columns after counting their non-empty cells; positional reading for multi-level headers; drop empty rows | `prep.ingest` | `test_ghost_columns_purged`, `test_positional_headers` | 1 |
| DP-3 | §5.3.2 step 2 | Cleaning of codings by declarative rules (code-plus-label values, recoding tables) | `prep.clean` | `test_coded_values_normalised` | 1 |
| DP-4 | §5.3.2 step 3 | Harmonisation through versioned mapping tables; unmapped values counted and reported | `prep.mappings` | `test_mapping_versioned_and_unmapped_reported` | 1 |
| DP-5 | §5.3.2 step 4 | Closed reference lists: an out-of-list value becomes missing, the row is flagged for manual realignment | `prep.checks` | `test_shifted_columns_flagged` | 1 |
| DP-6 | §5.3.2 step 4 | Validity bounds from the study pack (the eight-year rule in the Algerian pack); out-of-bounds set to missing and flagged | `prep.checks` | `test_validity_bounds` | 1 |
| DP-7 | §5.3.2 step 4 | Duplicates on keys are flagged, never silently removed | `prep.checks` | `test_duplicate_keys_flagged` | 1 |
| DP-8 | §5.2.3 | Record linkage in order: exact key, normalised name, residual to a manual review queue; cardinality asserted; null keys never match | `prep.linkage` | `test_linkage_order`, `test_null_keys_never_match`, `test_linkage_cardinality` | 1 |
| DP-9 | §5.2.5 | Matched and unmatched units of every enrichment are compared on observable variables | `prep.linkage`, `analysis.selection` | `test_attrition_report` | 1, 2 |
| DP-10 | §5.4 | Feature engineering from a declarative vocabulary of derivations; variable dictionary with source, formula, coverage | `prep.features`, `prep.dictionary` | `test_dictionary_complete` | 1 |
| DP-11 | §5.3.2 step 5 | Ambiguous zeros are never imputed; ratios use strictly positive pairs only | `prep.features` | `test_ambiguous_zeros_never_imputed` | 1 |
| DP-12 | §5.5.3 | Whitelist minimisation; direct identifiers never reach the analysis store | `prep.privacy` | `test_no_direct_identifier_in_store` | 1 |
| DP-13 | §5.5.3 | Random study identifiers; correspondence table encrypted and stored apart | `prep.privacy` | `test_correspondence_table_encrypted_and_separate` | 1 |
| DP-14 | §5.3.2 step 6 | Robust scaling, log1p for declared variables, one-hot encoding; representation is pluggable | `prep.encode` | `test_robust_scaling_matches_reference`, `test_encoder_plugin_interface` | 1 |
| DP-15 | §5.4.7 | Missing cells: neutral value plus availability indicator; count journaled; matrices free of missing values | `prep.encode` | `test_neutral_value_strategy` | 1 |
| DP-16 | §5.4.7 | Two nested spaces; report of how the documented space differs from the full one | `prep.spaces`, `analysis.selection` | `test_two_spaces`, `test_selection_contrast_finding` | 1, 2 |
| DP-17 | brief | Free text: URLs, e-mail addresses and phone numbers removed before modelling | `prep.text` | `test_contact_details_stripped` | 1 |

### 3.3 Analysis

| Id | Source | Requirement | Module | Test | M |
|---|---|---|---|---|---|
| AN-1 | §6.1.1 | k selection table for a range of k: inertia, silhouette, Davies-Bouldin, Calinski-Harabasz | `analysis.segmentation` | `test_k_selection_table` | 2 |
| AN-2 | §6.1.1 | Stability by resampling is the deciding criterion; mean and standard deviation of ARI for each candidate k | `analysis.segmentation` | `test_bootstrap_stability_recovers_planted_k` | 2 |
| AN-3 | §6.1.2 | Triangulation of k-means, Ward and Gaussian mixtures by ARI and matched diagonal; a divergent method is reported | `analysis.segmentation` | `test_triangulation_reports_all_pairs` | 2 |
| AN-4 | §6.1.2 | Robustness on principal components | `analysis.segmentation` | `test_pca_robustness` | 2 |
| AN-5 | §6.1.3 | Profiles on original variables, under disclosure control | `analysis.describe` | `test_profiles_on_original_variables` | 2 |
| AN-6 | §4.2.3 | Membership probabilities and cross-method disagreement flag borderline units | `analysis.segmentation` | `test_borderline_units_flagged` | 2 |
| AN-7 | §6.2.1 | Anomaly detection inside each segment by three detectors; per-segment radius from the k-distance curve | `analysis.anomalies` | `test_per_segment_eps`, `test_planted_anomalies_recovered` | 2 |
| AN-8 | §6.2.1 | Two-of-three concordance; contamination sensitivity band | `analysis.anomalies` | `test_concordance_rule`, `test_sensitivity_band` | 2 |
| AN-9 | §6.2.1 | A detector that flags an implausible share of a segment is reported as an artefact | `analysis.anomalies` | `test_detector_artefact_reported` | 2 |
| AN-10 | §6.2.2 | Anomalies reported as an aggregate profile against the rest | `analysis.anomalies` | `test_anomaly_profile_aggregate_only` | 2 |
| AN-11 | §6.2.5 | Composition of entry cohorts by segment; partial cohort marked; stock against flow | `analysis.describe` | `test_cohort_composition`, `test_partial_cohort_marked` | 2 |
| AN-12 | §5.4.4 | Renewal (or any declared survival signal) by cohort, for cohorts that reached their term | `analysis.describe` | `test_survival_signal_by_cohort` | 2 |
| AN-13 | §6.2.6 | Topic model on free text, topic shares by cohort, comparison with the official nomenclature | `analysis.topics` | `test_topics_by_cohort`, `test_nomenclature_comparison` | 2 |
| AN-14 | brief | Language detection before topic modelling | `analysis.topics` | `test_language_detected_first` | 2 |
| AN-15 | §4.2.5 | PCA and UMAP projections for inspection; no finding is attached to a projection | `analysis.projection` | `test_projection_has_no_finding` | 2 |
| AN-16 | §4.3.5 | Four filters with recorded status; a result is a finding only after all four | `validation.filters`, `findings.model` | `test_four_filters_gate` | 2 |
| AN-17 | §1.1.2, §6.3.3 | Each finding is tagged with evaluation functions | `findings.model` | `test_finding_has_function` | 2 |
| AN-18 | brief | Quadratic methods subsample in a documented way above a size threshold, and journal it | `analysis.segmentation` | `test_subsampling_journaled` | 2 |
| AN-19 | brief | Re-run on an updated registry and compare with the previous run | `analysis.compare` | `test_run_comparison` | 5 |

### 3.4 Data protection, LLM, product

| Id | Source | Requirement | Module | Test | M |
|---|---|---|---|---|---|
| PV-1 | §5.5.3 | Minimum cell size (default 5, configurable upwards only) on every table, chart, export and LLM input; small categories aggregated | `disclosure` | `test_no_cell_below_threshold_in_exports`, `test_no_cell_below_threshold_in_llm_input` | 3 |
| PV-2 | §5.5.3 | Quasi-identifiers aggregated before any output | `disclosure` | `test_quasi_identifiers_aggregated` | 3 |
| PV-3 | §5.5.4 | No unit-level label of fraud or failure anywhere | `disclosure`, `llm.lint` | `test_labelling_rule` | 3, 4 |
| PV-4 | §5.5.4, §7.4.5 | Any targeting suggestion states its incidence on the equity dimensions | `findings.model`, `llm.schema` | `test_targeting_requires_equity_incidence` | 4 |
| PV-5 | brief | Roles and an audit log of every access, run, validation and export | `api.auth`, `core.auditlog` | `test_audit_log_complete` | 5 |
| LL-1 | brief | Egress guard: LLM, embedding and HTTP targets restricted to loopback and private addresses; hosted model tags refused | `llm.egress` | `test_public_target_refused`, `test_cloud_tag_refused` | 4 |
| LL-2 | brief | LLM input is an evidence pack; never unit rows | `llm.evidence` | `test_evidence_pack_has_no_unit_rows` | 4 |
| LL-3 | brief | Structured output validated against a schema; every figure checked against the evidence pack; every claim cites a finding | `llm.guardrails` | `test_schema_validation`, `test_numeric_check_catches_invented_figure`, `test_uncited_claim_rejected` | 4 |
| LL-4 | brief | Causal-wording linter in French, English and Arabic | `llm.lint` | `test_linter_catches_causal_sentence` (three languages) | 4 |
| LL-5 | brief | Versioned prompts; all inputs and outputs logged; text is a draft until a reviewer accepts it | `llm.prompts`, `llm.log` | `test_prompt_versioned`, `test_draft_until_accepted` | 4 |
| LL-6 | brief | Reports are produced from deterministic templates when the server is down | `reports` | `test_report_without_llm` | 3 |
| LL-7 | brief | Evaluation harness against the gold file | `llm.eval` | `test_harness_scores_stub` | 4 |
| GN-1 | brief | A second study pack with individuals as units runs end to end with no engine change | `packs/` | `test_second_pack_end_to_end`, `test_engine_has_no_case_specific_strings` | 6 |
| GN-2 | brief | Determinism: same configuration and seed give identical outputs | whole pipeline | `test_determinism` | 1, 2 |
| GN-3 | brief | No egress: the pipeline passes with outbound network blocked | whole pipeline | `test_no_egress` | 4 |
| CF-1 | §7.4.4 | Counterfactual-readiness module, separate, labelled, with stated assumptions; since milestone 10b, readiness in the design advisor and effects as impact findings | `advisor.readiness`, `impact` | `tests/test_readiness.py`, `tests/test_designs.py` | 7, 10b |

---

## 4. Architecture

### 4.1 Layers

```
web/                      React + TypeScript single-page application, bundled assets only
src/polisight/
  api/                    FastAPI application: authentication, roles, routes, job endpoints
  jobs/                   database-backed job queue and worker
  store/                  SQLAlchemy models: studies, runs, findings, reviews, drafts, audit log
  cli/                    `polisight` command: runs a study pack end to end without the UI
  ----------------------- nothing below this line imports a web or database dependency
  core/                   study pack loading and validation, journal, run registry, hashing, seeds
  synth/                  synthetic data generators (one per shipped study pack)
  prep/                   audit, ingest, clean, mappings, checks, linkage, features, privacy,
                          encode, spaces, text, dictionary
  analysis/               segmentation, stability, profiles, anomalies, dynamics, text,
                          projection, selection, compare, scale
  validation/             the four filters
  findings/               finding model, deterministic statements, limits register
  disclosure/             minimum cell, aggregation of small categories, export gate
  reports/                deterministic templates: HTML, Word, PDF, methods annex
  llm/                    egress guard, client, evidence packs, prompts, guardrails, linter, harness
  counterfactual/         separate module (milestone 7); removed in milestone 10b, see SPEC_PHASE2.md section 21
packs/
  dz_startup_label/       pack.yaml, mappings/, reference_lists/, stopwords/
  <second pack>/          individuals as units
synthetic/                committed synthetic datasets (small)
tests/
```

Dependency rule, enforced by an import-linter contract in CI: `core`, `synth`, `prep`, `analysis`, `validation`, `findings`, `disclosure`, `reports`, `llm` and `counterfactual` form the analytics library and import none of `api`, `jobs`, `store`. The engine holds no string that belongs to a case: a test greps the library for case vocabulary (wilaya, ASF, label and so on).

### 4.2 Data flow and storage zones

```
source files (read-only, path given by the user, outside the repository)
   | ingest: whitelist, drop direct identifiers, keep linkage keys in memory only
   v
linkage (in memory)  ->  correspondence table  ->  vault (encrypted, separate directory, own key)
   | replace keys by study identifiers
   v
analysis store (pseudonymised unit table, matrices, corpus)      zone A: analysts only
   | analysis, validation
   v
results store (aggregates, candidate structures, diagnostics)    zone B: before disclosure control
   | disclosure gate
   v
findings, tables, charts, evidence packs, reports, exports       zone C: everything a non-analyst sees
```

Rules:

- Linkage keys that are direct identifiers (names, registration numbers) exist only in process memory and in the vault. They are never written to zone A.
- Free text is stored in zone A after contact details are stripped. It never leaves zone A: zone C receives top terms and shares only.
- The disclosure gate is the only path from B to C. The API serves decision-makers and reviewers from zone C exclusively. Unit-level flags (anomaly flags, segment labels) stay in zone A.
- The manual linkage review queue is the one place where a human sees identifying values. It is served from the vault, to analysts only, and every view is in the audit log.

### 4.3 Runs

A run is immutable: (study pack version, data hash, configuration, code version, seed) gives a run identifier, and every artefact carries it. A re-run with other parameters is a new run. The validation loop is implemented as runs plus decisions: a rejected structure points at the run that replaced it.

Run directory, when the CLI is used without a database:

```
runs/<run_id>/
  registry.json            data hash, configuration, code version, seed, library versions, timings
  journal.jsonl            one line per transformation (deterministic content, timestamp separate)
  audit.csv                quality checkpoints
  dictionary.csv           variable dictionary
  mappings/                the mapping tables used, with their versions
  store/                   zone A (unit level; never exported)
  results/                 zone B
  findings.json            zone C
  exports/                 zone C
```

### 4.4 Web application

Views map to the brief: study set-up; data quality (audit, journal, linkage rates, review queue); structure; atypical cases; dynamics; text; findings board; expert review workspace; insights and recommendations on three horizons; reports; run comparison; administration (users, roles, audit log, LLM endpoint).

French and English at delivery. CSS uses logical properties only (`margin-inline-start`, not `margin-left`) and the layout direction comes from the locale, so Arabic can be added without restyling. Charts are rendered with a library bundled in the build. A test scans the built bundle for any absolute URL.

Roles:

| Role | Can do | Sees |
|---|---|---|
| Administrator | Users, roles, configuration, LLM endpoint, audit log, vault key rotation | No study data by default |
| Analyst | Create studies, upload sources, run, tune, resolve the linkage queue, submit structures for review | Zones A, B, C |
| Expert reviewer | Rename, comment, accept or reject segments, anomaly profiles and topics; sign off | Zone C and the review material |
| Decision-maker | Read findings by evaluation function, insights, recommendations, reports | Zone C, accepted content only |

---

## 5. Schemas

Schemas are JSON Schema files under `src/polisight/schemas/`, versioned, and validated at every boundary. The outlines below fix the content; field names can still move in milestone 1.

### 5.1 Study pack

A directory:

```
packs/<pack_id>/
  pack.yaml
  mappings/<name>.csv          versioned mapping tables (value -> harmonised value)
  reference_lists/<name>.csv   closed lists, ordinal scales
  stopwords/<lang>.txt
  README.md
```

`pack.yaml`, shown with the Algerian values that illustrate each field:

```yaml
schema_version: 1
id: dz_startup_label
version: 1.0.0
title: {en: "Start-up label scheme (Algeria)", fr: "Dispositif du label start-up (Algérie)"}

policy_context:                      # entered by the evaluator; copied into evidence packs
  objectives: [...]
  instruments:
    - {id: fund_equity, label: {en: "Public equity fund"}, variable: benef_asf}
    - {id: tax_exemption, label: {en: "Equipment tax exemption"}, variable: demande_exo}
  actors: [...]
  jurisdiction: DZ

unit:
  id: firm
  label: {en: "firm", fr: "entreprise"}
  population_source: b1

sources:
  - id: b1
    description: "Consolidated registry of labelled entities"
    file: {match: "Copie_de_listes_labellis*version_4.xlsx", format: xlsx, sheet: "liste des startups"}
    read:
      header: {mode: single, row: 0}        # single | multi | positional
      drop_unnamed_columns: true            # ghost columns; non-empty cells are counted first
      drop_empty_rows: true
    columns:                                # whitelist: a column not listed here is never read
      num_label:       {source: "numero de label", role: linkage_key, identifier: direct}
      denomination:    {source: "Dénomination commerciale / الاسم التجاري", role: linkage_key, identifier: direct}
      annee_label:     {source: "année", type: integer, role: cohort}
      wilaya:          {source: "Wilaya / الولاية", role: quasi_identifier, aggregate_to: region}
      description:     {source: "Description courte du projet/ شرح مختصر للمشروع", role: free_text}
      # ...
  - id: b4
    file: {match: "STARTUPS*1.xlsx", format: xlsx}
    read: {header: {mode: positional, skip_rows: 3}}
    columns:
      denomination: {position: 1, role: linkage_key, identifier: direct}
      ca_n:         {position: 13, type: number}
      # ...
    deduplicate: {key: denomination_norm, order_by: annee_exercice, nulls: first, keep: last}

cleaning:                                   # ordered, declarative operations
  - {op: strip_code_prefix, column: wilaya, pattern: "^\\d+\\s*"}
  - {op: normalise_label, column: wilaya, case: upper, strip_accents: true}
  - {op: recode, column: genre, table: mappings/gender.csv, default: null}
  - {op: map, column: secteur, table: mappings/sector_families.csv, to: famille_secteur}
  - {op: closed_list, column: avancement, list: reference_lists/stage.csv, to: avancement_ord,
     on_violation: {set: null, flag: flag_decalage}}
  - {op: bounds, column: age_au_label, min: 0, max: 8, on_violation: {set: null, flag: flag_age}}
  - {op: flag_duplicates, key: num_label, flag: flag_doublon_label}

linkage:                                    # tried in order; residual goes to the review queue
  - id: b1_b2
    left: b1
    right: {source: b2, filter: "type_demandeur == 'Startup'"}
    keys: [{type: exact, left: num_label, right: num_label}]
    cardinality: many_to_one
    take: [annee_demande, completude_dossier]
  - id: b1_b3
    left: b1
    right: b3
    keys: [{type: normalised_name, left: denomination, right: denomination, profile: firm_name_fr}]
    cardinality: many_to_one
    on_multiple_right: first              # first | sum | count | review
    take: [asf_engagement, asf_taux_capital, asf_ratio_decaissement]
    indicator: benef_asf
    residual: review_queue

name_normalisation_profiles:
  firm_name_fr:
    case: upper
    strip_accents: true
    remove_tokens: [SARL, EURL, SPA, SPAS, SPASU, SNC, STE, SOCIETE, EI]
    keep: alphanumeric

features:                                   # closed vocabulary of derivations, no free code
  - {name: age_au_label, op: year_difference, a: annee_label, b: date_creation}
  - {name: ca_documente, op: is_positive, of: ca_n}
  - {name: croissance_ca, op: relative_change, new: ca_n, old: ca_n1, require: both_positive}
  - {name: va_par_employe, op: ratio, num: valeur_ajoutee, den: employes_b4, require: both_positive}
  - {name: implantation_alger, op: equals, of: wilaya, value: ALGER}
  - {name: completude_dossier, op: completeness, of: [field_a, field_b]}

blocks:                                     # A profile, B instruments, C outcomes, D availability
  A: [famille_secteur, region, implantation_alger, employes, age_au_label, cohorte, avancement_ord, forme_ord, genre]
  B: [benef_asf, asf_engagement, asf_taux_capital, asf_ratio_decaissement, demande_exo]
  C: [renouvellement, ca_documente, croissance_ca, va_par_employe]
  D: [present_base_fin, completude_dossier]

cohort: {variable: cohorte, partial: [2026], term_years: 4}
equity_dimensions: [genre, region]
survival_signal: {variable: renouvellement, read_for: cohorts_at_term}

spaces:
  full:       {blocks: [A, B, D], add: [renouvellement]}
  documented: {filter: "present_base_fin == 1", add: [croissance_ca, va_par_employe]}

representation:
  encoder: robust_onehot                    # plug-in name; gower and k-prototypes can come later
  log1p_then_robust: [employes, asf_engagement]
  robust: [age_au_label, avancement_ord, forme_ord, cohorte, asf_taux_capital, asf_ratio_decaissement, completude_dossier]
  binary: [benef_asf, demande_exo, renouvellement, present_base_fin, implantation_alger, ca_documente]
  one_hot: [famille_secteur, region, genre]
  missing: neutral_value_plus_indicator

text:
  fields: [description]
  strip: [url, email, phone]
  languages: {detect: true, expected: [fr, en, ar]}
  stopwords: {fr: stopwords/fr.txt}
  official_nomenclature: secteur

privacy:
  profile: dz_law_18_07                     # jurisdiction profile: thresholds, retention, wording
  min_cell: 5
  pseudonym: {prefix: SU, width: 4}
  quasi_identifiers: {wilaya: region, secteur: famille_secteur}

analysis:                                   # every default of METHOD.md section 15 can be overridden here
  seed: 42
  segmentation: {k_range: [2, 10], candidates: [3, 4, 5, 6]}

replication:                                # only the thesis pack has this section
  targets: reference/published_values.yaml
  quirks: [P1, P2, P3, A1, A2, A3, T1, T2, T3]   # see section 6; honoured only in replication mode
```

Design rules:

- Columns are a whitelist. The engine reads only what the pack names; everything else is dropped at ingestion and counted in the journal.
- Derivations and cleaning operations come from a closed vocabulary implemented and tested in the engine. A pack cannot carry code. If a new policy needs a new operation, it is added to the engine as a generic operation with tests.
- Every case-specific name (files, sheets, columns, dictionaries, the eight-year bound, segment names) lives in the pack. Segment names are not in the pack at all: they are produced by expert review and stored with the study.

### 5.2 Finding

```json
{
  "schema_version": 1,
  "id": "F-0007",
  "study_id": "...", "run_id": "...",
  "kind": "exposure_asymmetry",
  "status": "candidate | validated | rejected | artefact",
  "functions": ["allocation"],
  "statement": {"template": "exposure_asymmetry.v1", "text": {"en": "...", "fr": "..."}},
  "subject": {"structure": "segmentation", "space": "full", "segments": ["S2", "S3"], "variable": "benef_asf"},
  "statistics": [
    {"id": "F-0007.s1", "name": "take_up_rate", "value": 11.7, "unit": "%", "numerator_n": 22, "denominator_n": 188, "group": "S3"},
    {"id": "F-0007.s2", "name": "take_up_rate", "value": 4.7, "unit": "%", "numerator_n": 12, "denominator_n": 257, "group": "S2"}
  ],
  "robustness": {
    "stability": {"method": "subsample_ari", "resamples": 30, "fraction": 0.8, "mean": 0.991, "sd": 0.004},
    "triangulation": [{"pair": ["kmeans", "ward"], "ari": 0.544, "matched_diagonal": 899, "of": 1138}],
    "sensitivity": null
  },
  "filters": {
    "statistical":      {"status": "pass", "evidence": ["..."]},
    "robustness":       {"status": "pass", "evidence": ["..."]},
    "interpretability": {"status": "pass", "evidence": ["..."], "decided_by": "analyst-id", "at": "..."},
    "expert":           {"status": "pending | accepted | amended | rejected", "reviewer": null, "at": null, "comment": null}
  },
  "aggregate_contrast": {"aggregate_view": "...", "structural_view": "..."},
  "equity_incidence": [{"dimension": "genre", "statistics": ["F-0007.s3"]}],
  "limits": ["L-B1", "L-A4"],
  "expert_questions": ["..."],
  "disclosure": {"min_cell": 5, "suppressed": [], "checked": true},
  "provenance": {"data_hash": "...", "config_hash": "...", "code_version": "...", "seed": 42}
}
```

Kinds: `segment_structure`, `segment_profile`, `exposure_asymmetry`, `anomaly_profile`, `method_artefact`, `cohort_dynamic`, `survival_signal`, `topic`, `topic_trend`, `language_mix`, `selection_contrast`, `data_quality`.

Rules:

- `status` is `validated` only when the four filters are `pass` or `accepted`/`amended`. The decision-maker view shows validated findings only.
- Every number shown anywhere comes from a `statistics` entry with an identifier. This is what the numeric guardrail checks against.
- `statement.text` is generated by a deterministic template from the statistics. The LLM never writes a finding; it writes about findings.
- `method_artefact` findings cannot carry an evaluation function other than vigilance and cannot support a recommendation.

### 5.3 Evidence pack

The only thing the LLM receives.

```json
{
  "schema_version": 1,
  "pack_id": "...", "study_id": "...", "run_id": "...",
  "task": "segment_naming | narration | contrast | implications | recommendations | limits | expert_questions | qa | setup_suggestion",
  "language": "fr",
  "policy_context": {"objectives": [], "instruments": [], "actors": [], "jurisdiction": "DZ"},
  "variables": [{"name": "benef_asf", "label": {"fr": "..."}, "block": "B", "meaning": "..."}],
  "findings": [ /* finding objects, validated only unless the task is segment naming for review */ ],
  "limits": [{"id": "L-B1", "family": "method", "limit": "...", "incidence": "...", "mitigation": "..."}],
  "numeric_index": [{"ref": "F-0007.s1", "value": 11.7, "unit": "%", "finding": "F-0007"}],
  "rules": {"min_cell": 5, "causal_wording": "forbidden", "citation": "required"},
  "disclosure": {"checked": true, "min_cell": 5}
}
```

Rules: no unit identifier, no row, no free-text value; every count at or above the minimum cell or suppressed; `numeric_index` is the closed list of figures a generated text may use, each tied to the finding it belongs to. For `setup_suggestion` the pack holds column headers and value summaries (type, distinct count, most frequent values at or above the minimum cell), never rows.

### 5.4 Generated text

Insight, implication, recommendation and limit drafts share one envelope:

```json
{
  "kind": "recommendation",
  "claims": [{"text": "...", "cites": ["F-0007"], "figures": ["F-0007.s1"]}],
  "recommendation": {
    "horizon": 1,
    "actor": "...",
    "rests_on": ["F-0007"],
    "cost_and_legal_feasibility": "...",
    "dependencies": ["R-..."],
    "robustness_of_finding": "resistant | bounded | conditional",
    "equity_incidence": "...",
    "status_note": "informed orientation, not a prescription"
  },
  "review": {"state": "draft | accepted | edited | rejected", "reviewer": null, "at": null},
  "generation": {"model": "...", "prompt_version": "...", "evidence_pack": "...", "temperature": 0.1, "seed": 42}
}
```

### 5.5 Limits register

Limits are objects with `id`, `family` (data, method, scope), `limit`, `incidence`, `mitigation`, and `raised_by` (the pipeline step that detected it). Most are raised deterministically: a time lag between outcome data and entry cohorts, an enrichment whose matched and unmatched units differ, a modest silhouette, a residual-topic share above a threshold, no counterfactual (always), expert review pending. The LLM drafts wording; it does not decide which limits exist.

---

## 6. Quirks and ambiguities in the thesis scripts

Identifiers are referred to by the study pack (`replication.quirks`) and by tests. "Replication" is what replication mode does; "Product" is what PoliSight does by default.

### 6.1 Column headers known to the repository

The templates hold no header cells (section 1). These are all the headers that the scripts name:

- B1, sheet `liste des startups`: `année`, `numero de label`, `Dénomination commerciale / الاسم التجاري`, `Description courte du projet/ شرح مختصر للمشروع`, `Secteur d'activité / مجال العمل`, `Avancement du projet / مدى تقدم المشروع`, `Nombre d'employés / عدد العمال`, `Date de création / تاريخ الانشاء`, `Genre / الجنس`, `Wilaya / الولاية`, `Forme juridique/ الشكل القانوني`, `Les qualifications scientifiques et techniques des fondateurs / المؤهلات العلمية والفنية للمؤسسين`. Columns whose names contain `E-mail`, `Téléphone`, `NIN`, `Adresse`, `Nom/`, `Prénom` exist (the export step drops them). 49 real columns in total.
- B1, sheet `liste startup renouvellement`: `Dénomination commerciale / الاسم التجاري`. Sheet `Exoneration`: `AVIS`, `Raison sociale`. Sheet `Liste Scale up`: read, unused.
- B2, sheet `DBD Globale ` (trailing space): `Numero de label`, `Année`, `Type demandeur`, `Wilaya / الولاية`, `Genre`, `Description courte du projet/ شرح مختصر للمشروع`, and two columns matched by substring among `Description`, `CV`, `Date de création`, `business plan`.
- B3, first sheet: `Raison sociale`, `Montant Engagement`, `Taux Capital ASF`, `Total décaissement CCA`, `Etat financement`.
- B4, first sheet: read by position after skipping 3 rows. Columns 1 (name), 2 (headcount), 6 (fiscal year), 7 (production), 8 (consumption), 9 (value added), 13 (turnover n), 14 (turnover n-1).

### 6.2 Preparation (`pipeline_pretraitement.py`)

| Id | What the script does | Why it matters | Replication | Product |
|---|---|---|---|---|
| P1 | In `matrices()`, `esp1 = X.drop(columns=ca_documente...)` is overwritten on the next line by `esp1 = X.copy()`. Space 1 keeps `ca_documente`, a block C variable | The published 33 columns depend on it: 2 log-scaled + 7 scaled + 6 binary + 18 one-hot (9 sector families, 6 regions, 3 genders). Without it: 32. Space 2 is 33 + 2 = 35 | Keep `ca_documente` in space 1 | Space 1 is blocks A, B, D plus the survival signal, as the thesis text says. Difference from the replication partition is reported |
| P2 | Study identifiers are `SU` + a seeded permutation of row positions | Identifiers are reproducible by anyone who knows the row order and the seed, so they are not random | Seeded permutation | Random identifiers from the operating system's generator; mapping only in the vault |
| P3 | The correspondence table is written in clear as `CONFIDENTIEL_table_correspondance.csv` in the same folder as the analysis outputs. The exported cleaned sources keep firm names (`denomination`) and every column not matched by six name patterns | Contradicts §5.5.3 (encrypted, kept apart). No effect on published numbers | Not reproduced, even in replication mode: no number depends on it | Vault, encrypted, separate |
| P4 | The whitelist keeps `wilaya`, detailed `secteur`, `date_creation`, the free-text `description` and founders' qualifications in the pseudonymised study base | Fine quasi-identifiers and free text sit next to the analysis variables | Kept in zone A (needed for profiles and corpus) | Same, with access limited to analysts and aggregation enforced at the gate |
| P5 | `region_de()` maps every province not in its dictionary to `Sud` | A misspelt or unknown province silently becomes "South" | Same default | Unknown values are reported in the audit and go to an explicit `unmapped` bucket; the pack decides the default |
| P6 | `implantation_alger` and the one-hot `region_Alger` are both in the matrix | Algiers is counted twice in distances. This helps explain why S1 is 100 % Algiers and S3 0 % | Same | Same by default (the variable dictionary is the thesis's); the redundancy is reported by a duplicate-column diagnostic |
| P7 | `cohorte` is a scaled numeric feature of the segmentation space | The composition of cohorts by segment is then partly built in, most visibly for S5 | Same | Same by default, plus a diagnostic run that excludes the cohort variable and reports the ARI between the two partitions next to every cohort finding |
| P8 | `pd.get_dummies` gives a row of zeros to a missing category. §5.3.2 describes an explicit "not stated" category | Text and code differ | Row of zeros | Row of zeros by default (numbers match); the encoder can emit an explicit category |
| P9 | Scaling uses median and IQR with `or 1.0` when the IQR is 0; missing values are ignored in the quantiles, then set to 0. For space 2, the two added variables are scaled on the 226 units while the other columns keep full-population scaling | Mostly-missing variables (fund amounts, 8 % coverage) are scaled on the few observed values | Same | Same; the scaling parameters are stored in the run registry |
| P10 | `av.astype(str)` turns missing into the string `nan`; `av.notna()` is then always true and the out-of-list test relies on excluding `"nan"`. The closed list contains misspelt variants (`Prototype prét`, `Concept/idée`) | Works, by accident of string conversion | Same result through a clean implementation | Closed lists hold canonical values and declared aliases |
| P11 | Rows flagged `flag_decalage` are kept; only the offending cell becomes missing. Manual realignment is outside the script | Potentially misaligned rows stay in the analysis with their other cells | Same | Same, plus the manual review queue and a count of flagged rows in every profile's footnote |
| P12 | Age at label is a difference of years; values < 0 or > 8 become missing; unparsable dates become missing | The bound is the regulatory criterion | Same | Bounds come from the pack |
| P13 | B1-B2 join: label numbers are compared as strings after `astype(str)`. A missing number becomes `"nan"` on both sides and would match; a number read as float would become `"123.0"`. B2 is set as index without a uniqueness check, so a duplicated label number in B2 would multiply B1 rows | Works on the real files because B1 numbers are complete and the result has 1,138 rows | Same output; the engine asserts cardinality and reports any violation | Typed keys; null keys never match; cardinality declared and asserted |
| P14 | B1-B3: `drop_duplicates("cle")` keeps the first participation of a firm with several (108 participations, 103 names); amounts are not summed. A missing normalised name on both sides could match in a pandas join | Amount variables describe one participation | Keep first | Aggregation declared in the pack (`on_multiple_right`); null keys never match |
| P15 | B4 deduplication: `sort_values("annee_exercice", na_position="first")` then `drop_duplicates(keep="last")`. The sort is not stable by default and the fiscal year is missing for more than half the rows | For a firm whose rows all lack a year, which row is kept depends on the sort implementation. Possible source of version-dependent differences | Same call; if results differ from published values this is the first suspect | Stable sort with the original row order as the final tie-break, journaled |
| P16 | `present_base_fin = ca_n.notna()` after the join | Presence means "matched and turnover not missing", not "matched". 226 of 230 | Same | Indicator derived from the match itself; the pack can add a condition |
| P17 | `completude_dossier` is the share of filled cells among B2 columns selected by substring on the header. The journal says two fields | Fragile selection by name; the score takes three values | Same fields | Fields listed explicitly in the pack |
| P18 | The journal starts with a wall-clock timestamp, and one message hard-codes "232 zéros ambigus" | The journal is not deterministic, and one figure is not computed | Timestamps kept apart from content; the figure is computed | Same |
| P19 | `nettoyer_wilaya` has unreachable or no-op corrections (`"ORAN "`, `SETIF`); the region dictionary lists both `MSILA` and `M'SILA` | Harmless | Same result | Mapping table with aliases |
| P20 | `flag_annee_partielle` and `flag_doublon_label` are computed and never used in the matrices | The partial year is not treated apart in the scripts' cohort table | Same | The partial cohort is marked in every dynamic output |

### 6.3 Analysis (`ch6_*.py`)

| Id | What the script does | Why it matters | Replication | Product |
|---|---|---|---|---|
| A1 | "Bootstrap" stability draws 80 % subsamples without replacement, one generator seeded once per k (same subsamples for every k), `n_init=20` and `random_state=b` for subsample b, and computes ARI on all units including the 80 % used for fitting. The function default is 50 resamples; the call uses 30 | Defines the published 0.991 ± 0.004 | Same | Same default; out-of-sample ARI on the held-out 20 % is reported next to it |
| A2 | Gaussian mixture: `ch6_segmentation.py` uses full covariance, `n_init=5`; `ch6_profils.py` uses diagonal covariance, `n_init=10`. Published ARI values (0.244, 0.277) are the diagonal ones | Two specifications in two scripts | Both computed; diagonal retained | Diagonal default; full covariance attempted and its divergence reported |
| A3 | Segment names S1 to S5 are a hard-coded mapping of k-means label numbers (`{1: S1, 4: S2, 0: S3, 3: S4, 2: S5}`) | k-means label numbers are arbitrary and can change with the library version. The published order is neither by size nor by label | Segments are matched to the published ones by size and profile, never by label number | Canonical order: by decreasing size, ties by centroid. Names come from expert review |
| A4 | "899 on the matched diagonal" is not computed by any script; `ch6_profils.py` prints the k-means by Ward cross-tabulation | The definition is ambiguous: best one-to-one matching, or sum of row maxima | Both computed; the replication table reports which one gives 899 (Q8) | Optimal one-to-one matching (Hungarian) |
| A5 | `eps_coude` asks for 8 neighbours of each point in the set it was fitted on, so the point itself is the first neighbour: the k-distance is the distance to the 7th other point. The "elbow" is the largest vertical gap between the normalised sorted curve and the diagonal | Defines the published radii (1.44 to 2.78) | Same | Same |
| A6 | Isolation Forest and LOF use `contamination=0.05`, so each flags about 5 % of every segment by construction (their counts are identical in the published table) | Concordance is in practice the intersection of these two plus DBSCAN's noise | Same | Same, stated in the methods annex |
| A7 | The sensitivity loop varies contamination for both Isolation Forest and LOF; DBSCAN is unchanged. The comment says "contamination IF" | Defines 33 / 49 / 80 | Same | Same |
| A8 | Space 2 detection is run on the whole space, not inside segments, and LOF uses 15 neighbours (20 in space 1) | Defines the published 7 | Same | Same defaults per space, configurable |
| A9 | The space 2 block prints the three lowest and three highest individual growth rates among anomalies, and the thesis publishes the single maximum | Unit-level values | Never printed | Never output |
| A10 | The anomaly profile table has a cell of four (8.2 % of 49), and the per-segment table has detector counts of 2, 3, 4 and a concordant count of 4 | Below the minimum cell of five that the same thesis sets | Compared internally; displayed as suppressed (Q7) | Suppressed |
| A11 | Profiles: `part_femmes` divides by all units of the segment, missing gender included; mixed teams are not counted as women | Defines published shares | Same | Denominator stated with each share |
| A12 | PCA robustness uses the smallest number of components whose cumulative variance reaches 0.80 (`searchsorted + 1`) | Gives 10 | Same | Same |
| A13 | The cohort table includes the partial year 2026 as an ordinary row | §5.2.5 says it is treated apart | Same table | Marked partial; excluded from any "from first to last cohort" statement by default |
| A14 | No script computes membership probabilities, a dendrogram reading, the Dunn index or topic coherence, although the thesis plans them (§4.2.3, Fig. 4.3, Fig. 4.5) | Planned, not executed | Not needed | Membership probabilities and coherence are implemented; the Dunn index is optional |

### 6.4 Text (`ch6_tendances.py`)

| Id | What the script does | Why it matters | Replication | Product |
|---|---|---|---|---|
| T1 | Cleaning keeps ASCII letters only after accent stripping. Arabic text disappears entirely; digits disappear | A description written in Arabic becomes an empty document | Same | Language is detected first; non-Latin scripts are tokenised properly |
| T2 | A document with no term in the vocabulary gets a uniform topic distribution, and `argmax` assigns it to topic 1 | Empty documents inflate T1 | Same | Documents without vocabulary terms are counted apart and excluded from shares |
| T3 | URLs, e-mail addresses and phone numbers are not removed; `https`, `com`, `www`-like tokens appear among the top terms of three topics | The brief requires stripping before modelling | Not stripped (783 terms depend on it) | Stripped |
| T4 | No language detection; topic T2 is English | The brief requires detection first | Same | Detected first; language mix is its own finding |
| T5 | Topic numbers depend on the LDA initialisation | Version-sensitive, like A3 | Topics matched to the published ones by top terms | Canonical order by decreasing share |
| T6 | scikit-learn's LDA is used; the thesis text names gensim | Text and code differ | scikit-learn | scikit-learn |

### 6.5 Discrepancies between documents

| Id | Discrepancy | Position taken |
|---|---|---|
| D1 | Thesis: expert validation not yet conducted. Article: conducted with the scheme's managers, names confirmed with minor amendments | Gold file uses the thesis names with the article's English names. Q5 |
| D2 | Article Table 2 gives fund take-up of 6.4 % for S4 and 9.3 % for S5. The package profile table gives 7.2 % and 7.1 %. The package values are internally consistent: they imply 86 beneficiaries, the audited number | Package values used. Q6 |
| D3 | Variable dictionary says "24 real firms" for exemptions; the audit and the journal say 23 | 23 |
| D4 | Thesis Table 5.2 says 326 coded province values; the journal says 320. Table 5.3 says "realignment of 21 rows"; the audit says 14 (7 + 7) | Journal and audit values |
| D5 | Thesis Tables 5.2 and 5.3 say "8 to 10" sector families; the mapping table has 9 | 9 |
| D6 | Thesis Table 5.2 gives 48 positive turnovers and 37 growth pairs before deduplication; the audit gives 32 growth pairs after | 32 |
| D7 | The six published cohort counts (300, 205, 181, 174, 187, 90) sum to 1,137, not 1,138 | One unit has no cohort in 2021-2026, or one count is off by one. The replication command reports the cohort counts it finds. Q9 |
| D8 | Article Table 4 maps exceptional trajectories to a fifth function, "learning". Thesis and brief have four | Four functions; exceptional trajectories serve vigilance |

---

## 7. Replication mode and product mode

Two modes of the same engine, selected by `--mode` and recorded in the run registry.

- Replication mode reproduces the scripts' behaviour, quirks included, so that the published values can be checked on the real data. It exists for the thesis pack only. It prints a pass/fail table and never becomes the basis of findings shown to a decision-maker.
- Product mode is the default. It applies the corrections of section 6 and the data-protection rules of the brief.

Order of work in milestones 1 and 2, as the brief requires: reproduce first, then refactor. The first implementation of each stage is checked against the scripts by running both on the same synthetic data and comparing outputs exactly (the scripts are run from `reference/replication_package/code/` with patched paths, as a test oracle). Only then is the product behaviour added behind the mode switch.

If current library versions give numbers that differ from the published ones, the difference is reported in the pass/fail table with both values. Parameters are not tuned to match.

---

## 8. Data protection and disclosure control

### 8.1 Jurisdiction profile

A profile is a named set of rules: minimum cell size, which identifier types are direct, retention periods, whether the vault may be re-opened after linkage, and the wording of notices. `dz_law_18_07` is the first. A deployment may raise the minimum cell; no setting lowers it below 5.

### 8.2 Minimum cell rule

Applied by one function, the disclosure gate, to everything that crosses from zone B to zone C.

- A count below the threshold is suppressed, and so is any statistic computed on fewer units than the threshold (a median, a share, a mean).
- Complementary suppression: when one cell of a row or column is suppressed and its value could be recovered from the total, a second cell is suppressed or the small categories are merged into "other".
- Small categories are aggregated first (province to region, sector to family, then "other"), suppression is the fallback.
- Shares are published with their denominator. A share of 0 % or 100 % in a group is published only if the group is at or above the threshold and the complement cell rule holds; otherwise the bounds are reported ("fewer than 5").
- Extremes (minimum, maximum) of a variable are never published; quantiles are published when at least `min_cell` units lie on each side.
- Charts obey the same rule. Scatter plots of units (UMAP, PCA) show unit positions; they are available to analysts and, for review sessions, to expert reviewers under the confidentiality notice, with no hover data except segment and anomaly flag. They are excluded from exports by default. See Q7.
- The gate writes what it suppressed to the finding (`disclosure.suppressed`), so that a reader knows something was withheld.

### 8.3 Free text

Stripped of URLs, e-mail addresses and phone numbers at ingestion. Outputs are top terms and shares. A term is published only if it appears in at least `min_cell` documents (the vectoriser's `min_df` of 8 already guarantees it in the thesis pack). Example documents are never shown outside zone A.

### 8.4 Anomalies

Reported as an aggregate profile against the rest, and as attention points for expert review. Vocabulary is fixed in templates ("atypical", "attention point") and a labelling rule in the linter rejects generated text that calls units fraudulent, suspect or failing.

### 8.5 Audit log

Append-only table: who, when, what (login, view of a zone, run, parameter change, review decision, draft acceptance, export, vault access), on which study and run. Exports record the hash of the exported file.

---

## 9. Local LLM layer

### 9.1 Runtime facts checked in this session

From the Ollama documentation in its repository (`docs/api/openai-compatibility.mdx`, `docs/capabilities/structured-outputs.mdx`, `docs/cloud.mdx`, `docs/faq.mdx`), read on 18 December 2026:

- The OpenAI-compatible endpoint is `http://localhost:11434/v1/`. `/v1/chat/completions` supports `response_format`, `seed` and `temperature`. `/v1/embeddings` and `/v1/models` exist.
- Structured outputs: a JSON schema passed in `format` on the native API, or through `response_format` on the OpenAI-compatible API. The documentation recommends also placing the schema in the prompt and using temperature 0.
- Hosted models are addressed through a local, signed-in server with tags such as `gemma4:cloud`, or directly at `https://ollama.com/v1`. Cloud models do not support structured outputs.
- Cloud features can be disabled on the server: `OLLAMA_NO_CLOUD=1`, or `"disable_ollama_cloud": true` in `~/.ollama/server.json`.
- The default context window is 4,096 tokens, set by `OLLAMA_CONTEXT_LENGTH`.
- The model directory is set by `OLLAMA_MODELS`.

Not verifiable from here: the list of local Gemma 4 tags, their sizes and context lengths (the model library site is outside this environment's network). Milestone 4 ships `polisight llm doctor`, which the administrator runs on the model machine; it prints the tags present, their context length and whether a structured-output round trip succeeds. Q12.

### 9.2 Egress guard

One module owns every outbound connection of the application. Rules:

- The target host is resolved, and every resolved address must be loopback, private (RFC 1918, RFC 4193) or link-local. Host names that resolve to a public address are refused, and the check is repeated at connection time to defeat DNS rebinding. Redirects are not followed.
- Model tags are checked against a deny pattern for hosted routing (a `cloud` suffix or tag, and any pattern the administrator adds) and, when the server is Ollama, against `/api/tags`: a model that is not stored locally is refused.
- At start-up against Ollama the guard checks that cloud features are disabled and refuses to start otherwise, with the remedy in the message.
- No other module may import an HTTP client: an import-linter contract and a test enforce it.
- Proxy environment variables are ignored for LLM traffic.

The client uses plain HTTP calls to the OpenAI-compatible routes, with no vendor SDK, so that llama.cpp server and vLLM work by changing base URL and model name.

### 9.3 Tasks and prompts

One prompt template per task of the brief, each versioned (`segment_naming.v1` and so on), each bound to an output schema. Prompts are files in the repository; the version and the hash of the rendered prompt are stored with every generation.

Context budget: evidence packs are built per task, not per study, so that a pack fits a 8k context with room for the answer. The builder measures tokens with the server's tokeniser endpoint when available, falls back to a character estimate, and splits by finding family when a pack is too large.

### 9.4 Guardrails

Applied in order to every generation; a failure triggers one repair attempt with the error list, then a fallback to the deterministic template.

1. Schema: the output parses and validates.
2. Citation: every claim cites at least one finding that is in the evidence pack.
3. Figures, existence: every number in the text (digits, percentages, number words in the three languages, with locale decimal marks) matches an entry of `numeric_index` within rounding tolerance. Years and identifiers of segments and findings are whitelisted from the pack.
4. Figures, attribution: a number must belong to a finding that the same claim cites. This catches a real figure attached to the wrong fact (the gold file has such a case: 63 exists as matched renewals, not as anomalies).
5. Causal wording: a linter with patterns in French, English and Arabic (verbs and connectors of causation, impact vocabulary, counterfactual phrasing), with an allowlist for negated forms ("does not establish an effect").
6. Labelling: no unit or segment is called fraudulent, suspect, failing; no right or eligibility is attached to a segment.
7. Equity: a recommendation whose text targets a group must fill `equity_incidence` with a cited figure, or state that the incidence is unknown.

Generated text is a draft. It is shown with its evidence, is editable, and reaches the decision-maker view only after a reviewer accepts it; the acceptance is in the audit log.

### 9.5 Stub server

A small application implementing `/v1/chat/completions`, `/v1/models` and `/v1/embeddings`, serving recorded responses keyed by the hash of the request, with a mode that returns deliberately faulty answers (invalid JSON, invented figure, causal sentence, missing citation) for guardrail tests. CI runs the whole pipeline against it with outbound network blocked.

### 9.6 Evaluation harness

`polisight llm eval --pack dz_startup_label --gold reference/gold/dz_startup_label.gold.yaml --base-url ... --model ...`

- Builds an evidence pack from `reference/replication_package/aggregate_outputs/` completed by `reference/published_values.yaml`, under the disclosure gate.
- Runs the insight, contrast, implication, recommendation, limits and expert-question tasks.
- Scores: coverage of expected points by family (a point is covered when every concept group is expressed and a matching finding is cited); unverifiable figures (must be 0); causal sentences (must be 0); schema validity; share of recommendations with every field filled.
- Prints one table. No generated text is printed unless `--show-text` is given, and the evidence pack contains aggregates only.

Coverage by keyword groups is crude. It is a floor, cheap and deterministic. The harness also writes the generated text next to each gold point so that the author can judge quality by reading; an LLM-as-judge on the local model can be added later and is not needed for the pass/fail table.

---

## 10. Verification

### 10.1 Checks that CI runs on every pull request

| Check | Command (from the milestone that introduces it) | M |
|---|---|---|
| Data files | `python tools/check_data_files.py` | now |
| Lint, types, tests | `ruff check .`, `mypy`, `pytest` | 1 |
| Layering | `lint-imports` | 1 |
| Determinism | `pytest -m determinism`: the pipeline is run twice in separate processes on the synthetic data; every artefact hash is equal | 1, 2 |
| Oracle | `pytest -m oracle`: the thesis scripts and PoliSight in replication mode give identical outputs on synthetic data | 1, 2 |
| Disclosure | `pytest -m disclosure`: every export and every evidence pack is scanned for cells below the threshold | 3 |
| Guardrails | `pytest -m guardrails` | 4 |
| No egress | `pytest -m no_egress`: full pipeline with LLM calls to the stub, inside a network namespace that allows loopback only | 4 |
| Web application | `pytest tests/test_web.py`: roles and zones, review, audit log (`test_audit_log_complete`), append-only triggers, no foreign address in the interface | 5 |
| Browser | `pytest -m e2e`: the demonstration study in a headless browser, in English and French, after `npm ci && npm run build` in `web/` | 5 |
| Generality | `pytest -m generality`: second pack end to end; grep of the engine for case vocabulary | 6 |
| Packaging | `pytest -m packaging` (demonstration mode, schema version, Compose file, open-source files); CI job `packaging`: `docker compose up`, the demonstration, `tools/smoke_test.py --new-run` | 6 |
| Licences | `python tools/check_licences.py` on both lock files | 6 |
| Counterfactual module (until milestone 10b; now `tests/test_readiness.py` and `tests/test_designs.py`) | `pytest -m counterfactual`: run directory unchanged by the module, label and assumptions present, no estimate without a comparison pool and an outcome after entry, minimum cell, planted effect | 7 |
| Secrets | secret scan of the diff | 1 |

Determinism has a boundary that should be stated now: outputs are identical for the same configuration, seed, platform and locked dependency versions. Floating-point results of scikit-learn and UMAP are not guaranteed bit-identical across CPU architectures or BLAS builds, so the test compares within one environment, and the run registry records platform and library versions.

### 10.2 Checks run by the author on real data

Each is one command that prints a table and nothing at unit level.

```bash
polisight replicate --pack dz_startup_label --data /path/outside/the/repository
```

Prints one row per target of `reference/published_values.yaml`: target, published value, obtained value, PASS or FAIL. Counts under the minimum cell are shown as "<5" with their PASS or FAIL. It also prints the library versions. Delivered in milestone 2; a first part (matrices, audit, linkage) in milestone 1.

```bash
polisight llm eval --pack dz_startup_label --base-url http://localhost:11434/v1 --model <local gemma tag>
```

Prints the score table of section 9.6. Delivered in milestone 4.

One command is useful before milestone 1, to pin versions (Q13):

```bash
python -c "import sys,pandas,numpy,sklearn,scipy,umap,openpyxl;print(sys.version.split()[0],pandas.__version__,numpy.__version__,sklearn.__version__,scipy.__version__,umap.__version__,openpyxl.__version__)"
```

### 10.3 Synthetic data

The generator for the Algerian pack writes four workbooks with the structure of the real ones and their defects:

- B1 with thousands of unnamed ghost columns holding scattered cells, bilingual headers, coded province values ("16 [tab] Alger"), six spellings of gender, shifted rows (a name or a URL in the stage or legal-form column), duplicated label numbers, unparsable dates, non-numeric headcounts, ages beyond the bound, renewal and exemption sheets with an overloaded `AVIS` column and freely typed firm names;
- B2 with a trailing-space sheet name and half-empty descriptive fields;
- B3 complete, with several participations for some firms and names that differ from B1 by case, accents and legal-form tokens, some beyond exact matching;
- B4 with a two-row header, missing fiscal years, multi-year duplicates and ambiguous zero turnovers.

Marginals follow the published ones (cohort sizes, share of Algiers, gender, legal forms, sector counts, linkage rates). Structure is planted: five latent profiles that mirror the published ones, a small set of units that accumulate instruments, a few extreme growth pairs, and descriptions drawn from topic vocabularies in French, English and Arabic with an AI topic whose share rises by cohort. The generator returns the planted truth, so that tests can assert recovery (planted k has the best stability; planted anomalies are mostly found; the planted topic trend is detected).

Headers of the synthetic files are the ones known from the scripts (section 6.1), completed by plausible ones until the real templates arrive (Q1). Names, descriptions and identifiers are invented from word lists; no real firm name is used.

---

## 11. Milestones and acceptance

Each milestone is one branch and one pull request, ends with passing checks, updates `docs/PROGRESS.md`, and comes with the commands run and their output.

| M | Content | Accepted when |
|---|---|---|
| 1 | Engine core: study-pack schema and loader, Algerian pack, synthetic generator, preparation with journal, audit, dictionary, linkage with review queue, privacy (whitelist, vault), encoding, two spaces. `polisight prepare`. First part of `polisight replicate` | Oracle test passes for preparation; determinism test passes; on synthetic data the matrices have the expected shape; no direct identifier in zone A |
| 2 | Analysis: segmentation, stability, triangulation, profiles, anomalies, dynamics, text, projection, selection contrast, four filters, findings store. Full `polisight replicate` | Oracle test passes for the four analysis scripts; planted structure recovered; the author's replication table is reported |
| 3 | Disclosure gate and deterministic reports (HTML, Word, PDF) with the methods annex | Disclosure scan passes on every export; a report is produced with no LLM |
| 4 | LLM layer: egress guard, client, evidence packs, prompts, guardrails, stub, harness, `llm doctor` | Guardrail tests pass; no-egress test passes; the author's harness table is reported |
| 5 | Web application, roles, audit log, expert review workspace, run comparison | End-to-end browser test of the demonstration study in both languages |
| 6 | Docker Compose, offline bundle, single-machine mode, administrator and user documentation, second study pack, open-source files (README in two languages, contributing guide, code of conduct, security policy, citation file, changelog, templates) | Compose stack serves the demonstration; second pack runs with no engine change |
| 7 | Counterfactual-readiness module | Outputs are separate and labelled; estimates are produced only when a comparison group and post-treatment outcomes exist, with assumptions stated |

The open-source files are scheduled in milestone 6 with the documentation, except `LICENSE`, `SECURITY.md` and `CITATION.cff`, which arrive with milestone 1 because the repository may become public before milestone 6 (Q3, Q4).

---

## 12. Technical defaults: what I would change

| Default in the brief | Proposal | Reason |
|---|---|---|
| Python 3.11 or later | Support 3.11 to 3.13; develop and lock on 3.12; one lock file with hashes | The development environment has 3.13; scikit-learn and umap-learn wheels exist for all three. A hashed lock file serves both pinning and the offline bundle |
| Thesis libraries pinned | Pin to the versions that produced the published numbers if the author can report them (Q13); otherwise to current releases, with differences reported | The package gives lower bounds only |
| Topic modelling | scikit-learn LDA, not gensim | It is what the scripts use (T6), and it avoids a dependency |
| Language detection | A built-in, deterministic detector based on script and stop-word ratios for the pack's expected languages; a plug-in interface for a library detector | Library detectors either download models, are not deterministic, or are large. The need is to separate a few known languages on short texts |
| OpenAI-compatible client | Plain HTTP through the egress guard, no vendor SDK | Fewer dependencies, and one audited path for all outbound traffic |
| PDF export | HTML to PDF with WeasyPrint inside the Docker image; in single-machine mode, PDF is offered when its system libraries are present, HTML and Word always | WeasyPrint needs system libraries that a pip install cannot provide on every workstation |
| Correspondence table | Authenticated encryption with the `cryptography` package; key in a file outside the analysis store, permissions checked at start-up | A maintained primitive; key separation is what makes the table "stored apart" |
| Job queue | Database-backed, one worker process by default | As in the brief. Analyses are CPU-bound and last minutes; no broker is needed |
| UMAP | Kept as the thesis used it, with `random_state` set (which makes it single-threaded) | Required for determinism; acceptable at the target sizes |
| Determinism | Defined within one platform and one lock file (section 10.1) | Cross-platform bit identity cannot be guaranteed by the numerical libraries |

Dependency licences are recorded in `docs/DEPENDENCIES.md` from milestone 1 (name, version, licence), with a CI check that fails on a licence outside the allowed list.

---

## 13. Open questions

Decisions that are the author's to make. Each has my proposed default; milestone 1 proceeds on the defaults unless told otherwise.

| # | Question | Proposed default |
|---|---|---|
| Q1 | The templates hold sheet names only: the generator's list of known files uses underscores and the real files use spaces, so it copied zero header rows. Can the templates be regenerated with the header rows (B1 one row; B4 at least three; B2 sheet `DBD Globale `)? | Until then, the synthetic generator uses the headers known from the scripts and invents the others. Regenerated templates replace the current files |
| Q2 | The remote repository had no commit and no `main` branch, so there was nothing to open a pull request against | See the note in `docs/PROGRESS.md` on how the session-1 pull request was handled |
| Q3 | The brief says the repository is public; it is private today. The article is under double-anonymised review, and a public repository naming the thesis and its author would break that anonymity | Keep the repository private until the author decides. Nothing in it depends on visibility |
| Q4 | `CITATION.cff` must cite the thesis and its Zenodo record. No DOI appears in the attachments | The author provides the DOI; the file is written in milestone 1 with the thesis reference and a placeholder that CI flags |
| Q5 | Thesis and article disagree on whether expert validation took place. If it did, what are the amended segment names? | Gold file keeps the thesis names |
| Q6 | Article Table 2 gives fund take-up of 6.4 % (S4) and 9.3 % (S5); the package gives 7.2 % and 7.1 % | Package values, which are consistent with the 86 audited matches |
| Q7 | The public package itself has cells under five (four firms with a documented exemption among anomalies; detector counts of 2, 3 and 4; four concordant anomalies in S5). Should counts of detector flags and of anomalies per segment be treated as cells? | Yes. They are suppressed in every output and in LLM input; the replication table shows "<5" with PASS or FAIL. The anomaly finding reports the total (49), the band (33 to 80) and per-segment shares only where the count is at least 5. Unit scatter plots stay with analysts and review sessions |
| Q8 | How was "899 on the matched diagonal" obtained: best one-to-one matching of segments, or sum of row maxima? | Compute both; adopt one-to-one matching for the product |
| Q9 | The published cohort counts sum to 1,137. Where is the last unit? | Replication reports the counts found; no target is failed on this until clarified |
| Q10 | Which second study pack? | A vocational training programme for jobseekers: individuals as units; sources are enrolment register, attendance and certification, a placement follow-up covering part of the trainees, and free-text training goals; equity dimensions are gender and territory; cohort is the intake. Synthetic only |
| Q11 | Copyright holder for the licence file, and confirmation of MIT for code and CC BY 4.0 for documentation | "Yacine Oualid", as in the package's licence |
| Q12 | Which Gemma tag and which machine (memory, CPU only or GPU) will run the evaluation? | The harness takes the tag as an argument; `polisight llm doctor` reports what the server has. Prompts are budgeted for an 8k context |
| Q13 | Which library versions produced the published numbers? The command in section 10.2 prints them | If unknown, lock current releases and report differences |
| Q14 | The gold file marks as `derived` the fields that the thesis does not state for each recommendation (some actors, most equity incidences). Should the harness require them? | Required fields are scored only on `stated: thesis` content until the author has read the derived ones |
| Q15 | Replication mode needs `ca_documente` in space 1 (P1), the seeded identifiers (P2) and unstripped text (T3). Is it acceptable that replication mode still never writes identifiers in clear (P3)? | Yes: no published number depends on it |

---

## 14. Decisions taken during milestone 1

Where the implementation differs from the sketch above, this section is the reference.

| # | Topic | What was done | Why |
|---|---|---|---|
| M1-1 | Pack tables | Mapping tables and reference lists are YAML files with a `version` and a `map`, not CSV | The data-file guard rejects CSV outside the reserved directories, and it should stay that strict. The version is written in the journal entry of each mapping |
| M1-2 | Pack field names | As in `packs/dz_startup_label/pack.yaml` and `src/polisight/core/pack.py`: per-source `transforms`, `presence_groups`, links with `indicator.requires` and `matched_when`, `study_table.keep`, `replication.keep_in_space`, `replication.audit_map` | Section 5.1 said names could move |
| M1-3 | Study identifiers (P2) | Product mode: a permutation seeded by a secret derived from the vault key. Replication mode: the seeded permutation of the script | A fresh random draw at each run would break determinism (GN-2). With the vault secret, the same vault gives the same identifiers, and nobody without the key can recompute them |
| M1-4 | Exact keys (P13) | Missing keys never match, in both modes. Replication mode keeps the text form of each key value as the script does; product mode writes whole numbers without a decimal part | The script's behaviour on missing keys depends on the pandas version, so it cannot be reproduced reliably; no published number is known to depend on it |
| M1-5 | Presence in the financial base (P16) | The pack defines the indicator as "matched and turnover not missing" in both modes | It is the thesis definition of the documented sub-population (226). Changing it would change space 2 |
| M1-6 | Application completeness (P17) | Fields are found by header patterns declared in the pack; only whether a cell is filled is read, never its content | The real headers are unknown until Q1 is answered. Reading presence only keeps CVs and business plans out of memory |
| M1-7 | Overloaded exemption column | Not read | Nothing downstream uses it |
| M1-8 | Manual review queue | Written, encrypted, to the vault with the unmatched keys of each name link, and counted in the journal. Resolving it needs the review workspace of milestone 5 | A decision file edited by hand would hold names in clear |
| M1-9 | Whitelist count | The replication table compares the number of columns after the whitelist (37). The "before" count of the script (85) has no equivalent | The engine never loads a column that the pack does not name |
| M1-10 | Layering check | An AST test (`test_library_layering_and_no_network_client`) instead of import-linter | One dependency fewer; same guarantee at this size |
| M1-11 | Not done yet | Secret scan in CI; licence check in CI; DOI in `CITATION.cff` (Q4) | Deferred to the packaging milestone, except the DOI, which waits for the author |

Result of the oracle test (replication mode against the unchanged thesis script, on synthetic data, pandas 3.1.2, numpy 2.5.5 and 2.4.6): both analysis matrices, the study table, the corpus, the 24 audit checkpoints and the dictionary coverage are identical. The thesis script runs unmodified on these versions.

One finding from the oracle work, relevant to Q13: the script's B1-B2 join multiplies population rows when a label number appears twice among the start-up rows of B2 (P13). The published 1,138 rows show that the real B2 has no such repetition; the synthetic generator therefore writes each label number once.

---

## 15. Decisions taken during milestone 2

Where the implementation differs from the sketch above, this section is the reference.

| # | Topic | What was done | Why |
|---|---|---|---|
| M2-1 | Choice of k | Product mode retains the candidate k with the highest mean stability under resampling; ties go to the lowest dispersion, then to the highest silhouette, then to the smallest k. A pack may fix k (`analysis.segmentation.k`). Replication mode uses `replication.k` (5 for the Algerian pack) | The thesis makes stability the deciding criterion (AN-2). The published k is a fact of the thesis, so it sits in the pack, not in the engine |
| M2-2 | Segment names | Segments are named S1, S2, ... by decreasing size (ties by centroid). The label numbers of the algorithm stay in `store/segments.csv` | Label numbers change with the library version; a name by size does not. `replicate` matches our segments to the thesis segments by size |
| M2-3 | Stability | As the script: 30 subsamples of 80 % without replacement, nearest-centroid assignment, ARI on all units. Added: ARI on the held-out 20 % only, reported next to it | The ARI on all units includes the units used to fit. The held-out figure is the stricter reading; both are in `results/stability.csv` |
| M2-4 | Triangulation | All three pairs (k-means, Ward, diagonal Gaussian mixture) with ARI and two matched diagonals: best one-to-one matching, and sum of row maxima as in the script (quirk A4). The full-covariance mixture is attempted and its outcome reported | The row-maxima figure can match two segments to the same partner and so overstates agreement |
| M2-5 | Anomalies | Inside each segment: DBSCAN with the radius at the knee of the k-distance curve, Isolation Forest, LOF; a unit is atypical when at least two agree. A detector that flags more than `artefact_share` of a segment gives a `method_artefact` finding, tagged vigilance only. Extra spaces (the documented sub-population) are declared in the pack with their own LOF neighbourhood | Thesis section 6.2.1. The artefact is information about the method, never about the units |
| M2-6 | Topics | Product mode detects the language of each document first, models only the language declared in the pack, leaves out documents with no term of the vocabulary, and numbers topics by decreasing share. Replication mode does as the script: all documents, empty documents fall into the first topic, algorithm numbering (T1, T2, T4) | Mixed languages give topics that are languages. The counts by language are a finding of their own (`language_mix`) |
| M2-7 | Findings | `findings.json` holds every finding with statistics, the four filters, evaluation functions, limits, provenance and a two-language statement built from a template. Status: `candidate` until the expert filter is decided, `validated` only after a reviewer accepts, `rejected` (kept, with the reason) when a filter fails, `artefact` for method artefacts. The candidate k that were not retained are stored as rejected structures | AN-16, AN-17, and the thesis rule that rejected structures are kept. No finding can be validated in this milestone: the review workspace is milestone 5 |
| M2-8 | Minimum cell in findings | Each statistic carries its numerator and denominator. A statistic on fewer than `min_cell` units, or whose complement is below it, is stored with no value and listed under `disclosure.suppressed`. `replicate` prints `<5` and `withheld` the same way | Applies the rule of section 8.2 at the point where numbers are created. The export-level gate (secondary suppression across tables) is milestone 3 |
| M2-9 | Unit-level results | Segment membership, detector flags, projection coordinates and document topics are written to `store/` (zone B, pseudonymous). `results/` and `findings.json` hold aggregates only; a test checks that no study identifier appears there | Keeps the line between what a reviewer may open and what may be exported |
| M2-10 | Projection | PCA coordinates always; UMAP only with `--umap` and the optional `umap-learn` extra. No finding refers to a projection | UMAP pulls numba and is not needed by any result. Determinism of UMAP across machines is not guaranteed |
| M2-11 | Written precision | `results/k_selection.csv` is written with ten significant digits | The inertia differed by 1e-12 between two runs (order of summation across threads), which broke the byte-for-byte determinism check |
| M2-12 | Module names | `analysis.segmentation` (k table, stability, triangulation, borderline units, subsampling), `analysis.describe` (profiles, cohorts, survival signal, selection contrast), `analysis.topics`, `analysis.anomalies`, `analysis.projection`, `findings.model`, `validation.filters` | Fewer, larger modules than the sketch; the traceability table of section 3.3 is updated |

Result of the oracle test for the analysis (replication mode against the unchanged thesis scripts `ch6_segmentation.py`, `ch6_anomalies.py`, `ch6_tendances.py` and the cohort composition, on synthetic data): the k-selection table, the stability figures, the labels of the three methods, their ARIs, the PCA robustness, the segment profiles, the detector flags, radii, sensitivity band and second-space count, the topic terms, the document topics and the cohort composition are identical.

---

## 16. Decisions taken during milestone 3

Where the implementation differs from the sketch above, this section is the reference.

| # | Topic | What was done | Why |
|---|---|---|---|
| M3-1 | The gate | `disclosure.gate.protect(table, rule, min_cell)`. A rule names the count columns, the totals whose complement must be protected, the cells that add up to a published total, the categories that may be merged, the quantiles, the statistics that depend on each count, and the columns that never leave. Order: merge, primary suppression, complement, secondary suppression until nothing changes, quantile rule, dependent statistics | Section 8.2. One function for every table, so that a new table needs a rule and no new code |
| M3-2 | Aggregation first | Where a rule allows it, the categories that are small in some group are merged into "other (aggregated)", and the smallest remaining ones are added until the merged cell of every group is empty or reaches the minimum cell. The same categories are merged in every group of a variable | Section 8.2 ("aggregated first, suppression is the fallback"). Merging per group would let a merged cell be found again by subtraction across groups |
| M3-3 | Secondary suppression | When exactly one cell of a group that adds up to a published total is withheld, the smallest other cell (non-zero if there is one) is withheld too, in rows and in columns, until no group has a single withheld cell. A zero is published | A lone withheld cell is the total minus the others. This is the standard minimal rule; it does not solve the general audit problem (see M3-9) |
| M3-4 | Quantiles and extremes | A median is shown only on at least twice the minimum cell (so that `min_cell` units lie on each side). No minimum or maximum is exported | Section 8.2 |
| M3-5 | Independent scan | `disclosure.scan.scan_exports` reads the finished `exports/` directory: the CSV tables against the rules written in the manifest, the findings file, and each table of the HTML and Word reports (count columns are marked in the HTML). A table that the scan does not clear is not written; `polisight report` prints PASS or FAIL | The check must not share code paths with what it checks. Tested by putting a small cell back by hand |
| M3-6 | Sentences | A finding's sentence names the statistics it states (`quotes`). If one of them is withheld, the sentence is replaced by a fixed "figures are withheld" sentence, and `statement.withheld` is true | In milestone 2 the sentences were written from raw counts: on a small population a sentence could have stated a count under five |
| M3-7 | Rejected segmentation | When no segmentation passes its filters, tables that describe segments are not exported and the report says that no segment is described. The sentence of the structure finding follows the robustness filter ("stable" or "not stable enough", with the threshold) | PR-4: a structure under the threshold is not reported as a result. Found on a synthetic population of 120 units |
| M3-8 | What is exported | `exports/tables/*.csv` (20 tables on the demonstration study), `exports/findings.json`, the reports, and `exports/manifest.json` with the hash of every file, the rule of every table and what the gate did. Cells of the first and last cohorts are not repeated in the stock table and the topic-trend table, which give sizes and directions only | Section 8.5 (exports record the hash of the exported file). A cell published twice would have to be protected twice in the same way |
| M3-9 | Known limit of the gate | Protection is complete inside a table and for the totals the rules name. It does not search for combinations across different tables (for example a segment by sector cell against a cohort by segment cell). The data-quality audit is treated as counts of records and masked like any other count | A general cross-table audit is a linear-programming problem that this milestone does not take on. The tables exported together share few margins. The limit is to be stated in the administrator documentation of milestone 6 |
| M3-10 | Report model | A report is a list of blocks (heading, paragraph, bullets, table, figure) built once per language from the exports, then rendered. HTML is one file with inline styles and inline SVG: no script, no link, no remote address. Word holds the same text and tables; figures are not drawn there, the table after each figure carries its numbers. PDF is the HTML printed by WeasyPrint | Three formats that cannot disagree. No template engine was needed, so no dependency was added for it |
| M3-11 | Languages | English and French, from `reports/strings.py` and the two-language sentences of the findings. Limits and rejection reasons have French wording. Numbers use a point as decimal mark in both languages | The findings of milestone 2 write "29.1 %" in both languages; changing only the tables would make a report disagree with itself. To revisit with the interface languages in milestone 5 |
| M3-12 | Determinism | HTML and Word reports are identical byte for byte across runs (Word: fixed document dates and archive dates). PDF is not: WeasyPrint output differs between two runs on the same input, so PDF is outside the determinism test and is produced only on request (`--format pdf`) | Checked: two runs, same HTML, different PDF bytes, even with a fixed identifier |
| M3-13 | Dependencies | `python-docx` at run time. `weasyprint` as the optional extra `pdf`; it is in the lock file, and the PDF test is skipped where its system libraries are missing | Section 12 already made PDF conditional on system libraries |
| M3-14 | Figures | Two static figures: stability by candidate k (bars on one baseline, one colour) and composition of cohorts (stacked shares, fixed colour order, shares written in the bars, legend). A withheld share is not drawn; the rest of the bar is grey and named in the legend | Charts obey the same rule as tables (section 8.2). No hover layer: the report is a printable document and each figure sits above its table |

---

## 17. Decisions taken during milestone 4

Where the implementation differs from sections 5.3, 5.4 and 9, this section is the reference.

| # | Topic | What was done | Why |
|---|---|---|---|
| M4-1 | Egress guard | `llm.egress` is the only module that imports `socket`, `http`, `ssl` or `urllib` (the stub server imports `http.server`); a test walks the imports of the library. A target is accepted when every address of its host is loopback, RFC 1918, RFC 4193 or link-local; the socket is opened to the address that was checked, so the name is resolved once; redirects raise; `http.client` reads no proxy variable | Section 9.2. "Private" is the explicit list of networks, not Python's `is_private`, which also accepts documentation and benchmark ranges |
| M4-2 | Hosted tags | Refused: a tag ending in `cloud` after `:`, `-`, `_` or `/`, any pattern given with `--deny-tag`, and on Ollama a model absent from `/api/tags` or listed there with no size or with a `remote...` field | Section 9.2. The `remote...` and size test is a precaution: the documentation read in session 4 does not describe how a hosted model appears in `/api/tags` |
| M4-3 | Cloud features of Ollama | Not checked at start-up. `polisight llm doctor` prints the remedy (`OLLAMA_NO_CLOUD=1`, log line to look for) and reports "not checked" | Section 9.2 asked for a start-up check. The Ollama documentation (api.md, faq.mdx, cloud.mdx, read again on 19 December 2026) gives no route that returns this setting; it is visible in the server log only. The tag rules of M4-2 hold whatever the setting |
| M4-4 | Evidence source | Packs are built from `exports/findings.json` (zone C), and `release_findings` is applied again. Validated findings only; `--include-candidates` adds candidates and method artefacts for text meant for the review. Rejected structures are never sent | Section 5.3. Before milestone 5 no finding can be validated, so the option is what makes the layer usable for review |
| M4-5 | Pack content | Section 5.3, plus: `part` (which split), `years` and `segments` (whitelists of the figure check), numerators and denominators in `numeric_index` (`F-x.sN#n`, `#d`), numbers quoted by a statement (`F-x#text`) and by a limit (`L-x#text`), and context numbers (minimum cell, term of the cohort). Withheld statistics appear with their name and no value | The model must be able to say "38 of 331", and must see that a value exists but is withheld |
| M4-6 | Context budget | Character estimate (3.5 characters per token), 2,048 tokens kept for the answer and 1,400 for the instructions and schema. A pack over budget is split by family of findings, then inside a family. `--context-tokens` sets the window. No tokeniser endpoint is called | Section 9.3 allowed the estimate. Consequence: with a window of 8k a recommendation cannot rest on findings of two families; with a larger window one pack holds everything |
| M4-7 | Prompt form | The evidence is written in the prompt as compact lines, not as JSON; the pack itself is stored as JSON under `<run>/llm/evidence/`. Prompts are files `llm/prompts/<task>.v1.md` plus `system.v1.md` and `user.v1.md`; version and hash of the rendered prompt are stored in every draft and log entry | About half the size of the JSON form |
| M4-8 | Tasks | Eight tasks: segment naming, narration, contrast, implications, recommendations, limits, expert questions, question answering. `setup_suggestion` is not delivered | It needs the value summaries of the study set-up step, which milestone 5 builds |
| M4-9 | Limits task | The pack of the limits task holds the register and no finding; a claim cites the identifier of its limit. In every other task only findings can be cited | Section 5.5: the model words the limits, it does not choose them |
| M4-10 | Output envelope | Section 5.4, flattened: a draft holds the fields of its item (`claims`, `recommendation`, `segment`, `name`, `aggregate_view`, ...) next to `id`, `kind`, `language`, `source` (`model` or `template`), `review` and `generation` (with `prompt_hash`) | One schema per task is simpler for a small model than one envelope for all |
| M4-11 | Repair and fallback | One repair attempt with the list of violations. After it, items without violation are kept and the others dropped (`partial`). If nothing is left: narration falls back to the sentences of the findings and the limits task to the register, marked `source: template`; other tasks draft nothing | Section 9.4 said "fallback to the deterministic template". Keeping the clean items avoids discarding seven good items for one bad one; no deterministic text exists for a recommendation |
| M4-12 | Figure check | A number is verified by value within the rounding its own precision implies ("57 %" verifies 57.1). A percentage is verified against percentages only. Integers up to 3 pass as enumeration unless a unit noun follows; an integer under the minimum cell followed by a unit noun is always refused; years and identifiers listed in the pack pass. Number words are read from two upwards in English and French and from two in Arabic; "one", "un", "une" are not read as numbers; "doubles", "a fifth" are not verified | Section 9.4, items 3 and 4. The percentage rule was added after a test showed "40 %" verified by an implied count of 40 |
| M4-13 | Causal linter | Pattern families: causal verbs, causal connectors, impact vocabulary, counterfactual phrasing, and a policy term followed by a verb of change. Policy terms come from the pack (`llm.policy_terms`) plus generic words. A negation in the twelve words before the match excuses it, except for counterfactual phrasing; vocabulary of evaluation design ("impact evaluation", "stock effect") is allowed; "test the efficacy of" is allowed | Section 9.4, item 5. Checked against the gold file: the six forbidden sentences are caught and none of its reference texts is flagged (`test_gold_statements_pass_the_linter`). To reach that, "produces" was removed from the verbs of change, because the thesis writes "the scheme ... produces differentiated access in fact" |
| M4-14 | Labelling and rights | Pejorative labels (fraud, suspect, failure, abuse and their French and Arabic forms) unless negated; a right, eligibility, exclusion, priority or sanction in a sentence that names a segment, unless negated. A proposed segment name passes through the same rule | Section 9.4, item 6; PV-3 |
| M4-15 | Equity | A recommendation whose title or claims name a segment or use targeting vocabulary must quote in `equity_incidence` a figure of a finding it cites, or say that the incidence is unknown or to be assessed | PV-4 |
| M4-16 | Review | `review()` records accepted, rejected or edited, with reviewer and time, in the draft and in `<run>/llm/log.jsonl`. An edited text passes the guardrails again. A new generation never overwrites a reviewed draft. `released_drafts()` returns accepted and edited drafts only. Reports do not include them yet | The review screen and the audit log proper are milestone 5 (PV-5); reports stay free of generated text until then |
| M4-17 | Harness evidence | `reference/gold/dz_startup_label.evidence.yaml`, written by `tools/build_gold_evidence.py` from the public aggregate outputs and `reference/published_values.yaml`; a test rebuilds it and compares. Numerators of percentages are implied by percentage and denominator. Findings are candidates (the thesis reports no expert validation) | Section 9.6. The builder is case material, so it is outside the engine |
| M4-18 | Withheld in the harness evidence | The count of concordant atypical cases in S5 (4) and in S3 (6, so that the first cannot be recovered from the total of 49), the share of documented exemptions among atypical cases (four firms), and the median growth of the 7 atypical cases of space 2 (+190 %: a median of fewer than ten units) | The gate applies to published figures too (Q7). The +190 % is a headline figure of the thesis: gold points I10 and C4 expect it, and the model cannot state it. To be decided by the author |
| M4-19 | Harness scores | Coverage per family on the drafts kept (limits: by limit identifier; recommendations: by `rests_on`; contrasts: by cited finding, C6 excluded since it cites none). Violations are counted on first answers (what the model does unaided) and re-measured on kept drafts (must be 0). Verdicts: server errors, schema validity of first answers, the two "must be 0" rows, completeness of recommendations. Coverage has no threshold | Section 9.6 sets no threshold for coverage; the author judges it with the texts written by `--out` |
| M4-20 | No egress | `pytest -m no_egress` runs preparation, analysis, reports, drafting and the harness against the stub while every socket connection to a non-loopback address fails the test, with proxy variables set to a public address. CI runs it a second time inside a network namespace that has a loopback interface only | GN-3 |
| M4-21 | Dependencies | None added. The client is `http.client` behind the guard | Section 9.2 |
| M4-22 | Languages | Drafts in English or French (the languages of the finding sentences). The linter and the number reader also cover Arabic | Arabic generation needs Arabic finding sentences: not in the engine yet |

---

## 18. Decisions taken during milestone 5

Where the implementation differs from sections 4.4 and 8.5, this section is the reference.

| # | Topic | What was done | Why |
|---|---|---|---|
| M5-1 | Layers | Three packages around the library: `store` (SQLAlchemy models), `jobs` (queue and worker), `api` (FastAPI). The library imports none of them and no web or database dependency; a test walks the imports. They install with the extra `web`; the command line works without it | Section 4.1: the method must stay usable as a library |
| M5-2 | Database | SQLite by default (`<home>/polisight.db`), any SQLAlchemy address through `POLISIGHT_DATABASE_URL` (PostgreSQL in the Compose set-up of milestone 6). Tables are created at start; there is no migration tool yet | One process and one file are enough for single-machine mode. Migrations come with packaging, before any release that changes a table |
| M5-3 | Jobs | A table of jobs and one worker thread inside the server process. A job left running by a stopped server is marked failed, never re-run silently. No Redis | Section 12 already proposed dropping Redis. Runs are long and rare; one at a time also bounds memory |
| M5-4 | Sessions | Password hashed with scrypt (standard library); a random session token whose SHA-256 is stored; cookie `HttpOnly`, `SameSite=Strict`, `Secure` with `--secure-cookies`; eight hours; five failed attempts lock a name for five minutes; changing an account closes its sessions. Every state-changing request must carry the header `X-Requested-With: polisight` | No external identity provider on an isolated network. The header cannot be set by a form posted from another site, which closes cross-site request forgery without a token store. Single sign-on (LDAP, OIDC inside the network) is not built |
| M5-5 | Roles and zones | Administrator: accounts, audit log, model server; every study route answers 403. Analyst: studies, runs, zone C, the preparation journal (zone B), drafts, reports, comparison. Reviewer: zone C, decisions, sign-off, draft review, reports. Decision-maker: runs that a reviewer signed off only, validated findings only, accepted drafts only, no report, no journal. No route serves zone A, the vault or a file of `results/` | Section 4.4. Stricter than its table on one point: the browser never shows unit-level rows, to anyone. The analyst works at unit level on the server with the command line. Unit views (scatter plots, linkage review queue) need a design for what a browser may hold and are not built |
| M5-6 | Study set-up | A study is a shipped pack plus a directory of source files on the server, inside a directory the administrator declared with `--data-root`. No upload through the browser, no pack editor | Real data never transit through a browser; a path outside the declared roots is refused. Editing a pack (column mapping, parameters) in the browser, and the `setup_suggestion` task that depends on it, are deferred |
| M5-7 | Runs | Each run has its own directory and its own vault under `<home>` (`runs/study-N/run-M`, `vaults/study-N/run-M`); the web runs product mode only | A run is immutable (section 4.3); one vault per run keeps pseudonyms unlinkable between runs unless the vaults are opened |
| M5-8 | Expert review | Decisions are an append-only history in `<run>/reviews.json`; the last decision on a finding applies when findings are read (`validation.review.reviewed_findings`): accepted or amended makes a finding validated when its first three filters hold; a rejected or artefact finding cannot be validated; an amendment needs a name or a comment. Sign-off is refused while a candidate remains, and any later decision removes it | The run directory stays immutable; the fourth filter becomes a recorded act of a named reviewer (PV-4) |
| M5-9 | What the model receives | `llm.generate.released_findings` now reads the reviewed findings: drafting on a signed-off run uses validated findings | Rule of the brief: validated aggregate findings only. Before a review every finding is a candidate, and drafting then needs the explicit `include_candidates` |
| M5-10 | Reports in the web application | The files written by the run are offered to analysts and reviewers, each download logged with its SHA-256. They are not offered to decision-makers | The report of a run is written before the review, so it presents every finding as a candidate. Regenerating reports from reviewed findings, with accepted drafts inserted, is the next step and is not built |
| M5-11 | Run comparison | `analysis.compare.compare_runs`: retained structure of each run, cohort composition and survival signal side by side (a withheld cell stays withheld), and the agreement of the two segmentations (adjusted Rand index, share of units kept together) on the units present in both runs. The agreement opens both vaults, in memory, for analysts only, is masked when a group of units is below the minimum cell, and is logged as a vault access | Section 4.4. Segments are numbered independently in each run, so compositions are compared through the agreement index |
| M5-12 | Audit log | One table, written by the API on login, failed and locked login, refusal for role, view of a resource, study and run creation, job end, review decision, sign-off, draft request and decision, export (with file hash), vault access, account and model-server changes. Database triggers refuse `UPDATE` and `DELETE` (SQLite and PostgreSQL). Entries hold identifiers and counts, never a statement, a comment or a name given by a reviewer | Section 8.5, PV-5 (`test_audit_log_complete`). A database administrator can still drop the trigger: shipping the log to a write-once store is an operational measure for the administrator guide (milestone 6) |
| M5-13 | Interface | React and TypeScript built with Vite, in `web/`; no router, component or chart library, no web font. Charts are SVG drawn by the application, each next to its table; colours are a fixed categorical order checked for colour-vision deficiencies; a withheld cell is shown as such. Light and dark themes | Section 4.4 planned a bundled chart library; three chart forms did not justify one, and fewer packages means less to audit on an isolated network |
| M5-14 | Languages | English and French, switchable at any time; the interface strings are typed so that a missing French string fails the build. Logical CSS properties only; the direction comes from a table per language. Findings are shown in the language of the interface; the questions for the reviewer, the reasons of rejection and the names of tables and columns come from the engine in English | Section 4.4. Arabic needs a translation table and an entry in the direction table, no restyling. Translating engine-side wording belongs with the report strings |
| M5-15 | No foreign address | The server sends a content security policy limited to its own origin; tests scan the sources and the built bundle for any other host; the browser test records every request and fails on one to another origin | Rule of the brief: no CDN, no telemetry, no runtime download |
| M5-16 | Build product | The built interface (`src/polisight/api/static/`) is not committed. `pytest -m e2e` and the bundle scan are skipped when it is absent; CI builds it in a separate job and runs them | A committed bundle would drift from its sources. Shipping it inside the wheel and the container image is milestone 6 |
| M5-17 | Server process | `polisight serve` listens on 127.0.0.1 by default and writes no access log; TLS is left to a reverse proxy inside the network | The audit log is the record of access; a second log of request lines would be a second place to protect |


---

## 19. Decisions taken during milestone 6

Where this section differs from section 18 (M5-2, M5-10, M5-16), this section is the reference.

| # | Topic | What was done | Why |
|---|---|---|---|
| M6-1 | Second study pack | `packs/training_jobseekers`: a fictional training programme for jobseekers. Individuals as units, three CSV sources, one link by key and one by name, English free text, another cohort variable, another survival signal. With its synthetic generator (four planted profiles) | Acceptance of milestone 6. The case differs from the first on every axis a pack can express: unit, file format, language, linkage, variables |
| M6-2 | What the second pack found in the engine | Two defects, both general. Anomaly detection raised an error on a segment with fewer units than its neighbourhood size: such a segment is now reported as not examined, with the limit `L-anomaly-small-segment`. A finding about several languages was raised when all text was in one language: it is now raised only when more than one language has documents or some documents are not modelled. Replication mode named one column of the first pack literally | "The second pack runs with no engine change" is read as: no change that is specific to the pack. These were faults that the first case never triggered. On the first pack the outputs are unchanged: the oracle and determinism tests pass as before |
| M6-3 | Case vocabulary in the engine | `tests/test_generality.py` collects the names declared by every pack (sources, variables, spaces, categories) and fails if one appears in the engine's code. Eight ordinary words that a pack may also use are listed in the test | SPEC 10.1, generality. The list of exceptions is short and visible |
| M6-4 | Reports after the expert review | Once a run is signed off, the reports are written again under `<run>/reviewed/` from the reviewed findings: names given by the reviewer, rejected findings left out, accepted texts in a section of their own, marked as drafted by a model and accepted by a named role. The first reports under `exports/` are not touched. Any later decision removes the reviewed reports with the sign-off. Decision-makers may download them | Supersedes M5-10. The run stays immutable; `reviewed/` is derived from the run and `reviews.json` and has its own manifest with hashes |
| M6-5 | Schema version | The database stores a schema version. At start, registered steps bring an older database to the current version; a database written by a newer version is refused, unchanged. Version 1 is the schema of milestone 5; there is no step yet. No migration library | Supersedes M5-2. One table of plain SQL steps is enough until the schema changes often; Alembic would add a dependency and a second description of the tables |
| M6-6 | Interface in the wheel and the image | The built interface is package data. The wheel built by `tools/build_offline_bundle.py` and the image carry it; the repository still does not | Supersedes M5-16 |
| M6-7 | Single-machine mode | `polisight demo`: synthetic data for every shipped pack, four accounts with one random password printed once, a first run, then the server, on SQLite, in `~/.polisight-demo`. `polisight serve` with SQLite remains the single-machine mode for real use | Section 11. The demonstration never touches real data and says so |
| M6-8 | Image | Two stages: Node builds the interface; `python:3.13-slim` receives the hashed runtime lock (`requirements-runtime.lock`, a subset of the full lock without test tools), PoliSight and the packs. Unprivileged user, read-only file system, no capability, health check on `/api/health`. No model weights, no model server | Smaller surface to audit. A test checks that the runtime lock is a subset of the full lock |
| M6-9 | Compose | Two services, `app` and `db` (PostgreSQL 17). The database is on an internal network with no route out and no published port. The password is a file secret read by both; the address of the database carries a `{password}` placeholder, so no secret is in the file, the environment or an argument. The application is published on 127.0.0.1 | Section 11 |
| M6-10 | Outbound traffic of the application container | Not blocked by the Compose file: a container that publishes a port sits on a bridge network, and Docker routes it out. The administrator guide tells the operator to deny it at the host firewall. The no-egress test (section 10.1) remains the evidence that the software opens no outbound connection | Stated rather than hidden. An egress-proof default needs a reverse-proxy container in front of an application on an internal network: left to the operator, who usually has a proxy already |
| M6-11 | Model server | Not in the Compose stack and not in the bundle. The administrator enters the address of a server the organisation already runs | Rule of the brief: weights are never bundled. An Ollama overlay could not be tested here and is not shipped |
| M6-12 | Offline bundle | `tools/build_offline_bundle.py`: both images as one archive for `docker load`, the hashed wheelhouse, PoliSight's wheel, Compose file, packs, documentation, smoke test, `SHA256SUMS`. Built on a connected machine of the target architecture | Section 11. Checked here without the images: installation with `--no-index` from the wheelhouse, then the demonstration |
| M6-13 | Packaging check | CI job `packaging`: builds the image, starts the stack, loads the demonstration, runs `tools/smoke_test.py --new-run` (health, interface, content security policy, sign-in, tables, findings, report, a new run through the queue on PostgreSQL), then checks that the database container has no route out | SPEC 10.1, packaging |
| M6-14 | Licences | `tools/check_licences.py` reads the licence of every locked package as installed and fails on one outside the accepted families. One reviewed exception: psycopg (LGPL-3.0), used unmodified as a library | `docs/DEPENDENCIES.md` announced this check for the packaging milestone |
| M6-15 | Open-source files | README in English and French, contributing guide, code of conduct (adapted from the Contributor Covenant 2.1), changelog, issue and pull request templates. No e-mail address anywhere: conduct and security reports go through the repository's private reporting form. A test checks presence and the absence of addresses | Section 11. The guides were first delivered in English; their French versions (`docs/ADMIN_GUIDE.fr.md`, `docs/USER_GUIDE.fr.md`) were added after milestone 7, and a test keeps the commands and the section structure of the two languages identical |

Not delivered in milestone 6: an egress-proof Compose default (M6-10); an Ollama overlay (M6-11); images for more than the build machine's architecture; signed images or a software bill of materials. Still open from milestone 5: source upload and pack editing in the browser, unit-level views, draft editing in the browser, single sign-on, engine-side wording in French.

---

## 20. Decisions taken during milestone 7

> Milestone 10b of phase 2 removed this module: its conditions and calendar are in the design advisor, its estimates are registered designs under a locked plan (`docs/SPEC_PHASE2.md`, section 21). This section is kept as the record of milestone 7.

The counterfactual-readiness module (CF-1, thesis §7.4.4). It is the only part of PoliSight that speaks of effects, and it is built so that it cannot be mistaken for the analysis.

| # | Topic | What was done | Why |
|---|---|---|---|
| M7-1 | Separation | A package of its own (`polisight.counterfactual`), imported only by the command line, the job runner and the API. It reads a finished run and writes to `<run>/counterfactual/` only: `design.json`, one note per language, a manifest. A test hashes the whole run directory before and after and finds it unchanged; the design is not in `findings.json`, not in `exports/`, not in a report, and the evidence packs of the language layer hold none of its variables or vocabulary | Rule of the brief: its outputs never mix with the exploratory findings (`test_counterfactual_outputs_never_in_findings`) |
| M7-2 | Label | Every output opens with the same sentence, in the language of the reader: preparation of an impact evaluation, separate from the findings, no figure is an established effect of the policy. It is the first element of the note, the first line of the command's output and the banner of the tab | Section 11: outputs are labelled |
| M7-3 | Readiness, always | Six conditions, each met, partly met or not met, with the reason: a retained segmentation (stratification), a cohort calendar, a comparison pool, an outcome observed after entry in both groups, the same outcome before entry, participants with comparable units in the pool. With them: the segments and their sizes, and by cohort the participants, the comparison units, those whose outcome is observed, and whether the observation window is complete | The thesis names three materials (segmentation, calendar, unsuccessful applications). For the case of the thesis the answer is: the first two exist, the others do not, and the module says what to collect |
| M7-4 | Estimates, only on conditions | Produced only when the pool and an outcome after entry exist with at least 30 units in each group. Otherwise the outcome list is empty and the note says that no estimate is produced. Tests remove the pool, the file, the outcome and most of the pool in turn | Section 11 |
| M7-5 | Pack section | `counterfactual:` in the pack: the comparison source (same schema, whitelist and operations as any source), the covariates measured before entry, the outcomes (`post`, optional `pre`), the matching rule. A comparison source that reads a direct identifier is refused. The first pack declares nothing; the second declares a waiting list | Nothing case-specific in the engine |
| M7-6 | The comparison pool is never stored | It is read in memory when the design is computed, from the data directory, and only aggregates are written. It has no pseudonyms and no vault because no unit of it is kept | The pool holds people who did not enter the programme: the least that can be done with their records is done |
| M7-7 | Matched estimate | Exact matching on coarsened covariates: cells are the entry cohort, the exact variables and quantile bins of the numeric ones (edges from the participants). A cell is used when it holds at least the minimum cell of each group. The estimate is the participants-weighted mean of the cell differences, with an analytic standard error and a normal 95 % interval. The share of participants inside used cells is reported | Transparent, deterministic, no model to tune, no added dependency; the cells are the disclosure unit as well. A propensity-score model would hide its specification; nearest-neighbour matching has no valid simple interval |
| M7-8 | Difference in differences | With an outcome before entry: change of the outcome, participants minus comparison, with a Welch standard error; and the same inside the matched cells. One period before entry: the parallel-trends assumption is stated as untestable here | Brief: "matched or difference-in-differences estimates" |
| M7-9 | Reading aids | The raw difference is shown as a reference and named as such. A balance table gives standardised differences before and after matching, including the outcome before entry: when it stays unbalanced after matching, an unrecorded difference between the groups is likely. The note tells the reader that where the designs disagree, an assumption fails | An estimate without its diagnostics invites over-reading |
| M7-10 | Assumptions | Each estimate lists the assumptions it needs (selection on recorded characteristics, common support, parallel trends, no interference, same measure), numbered and written out under the table in both languages | Section 11: assumptions stated |
| M7-11 | By segment | The matched design restricted to the participants of each segment, each compared with the comparison units of its own cell. Withheld under 20 matched participants. A further stated assumption: segments are exploratory, sub-group figures are less precise, and differences between segments are not tested | Thesis: the segmentation supports stratified comparisons. Comparison units are not assigned to segments |
| M7-12 | Minimum cell | Every count in the design is withheld under five, with a second count withheld when one could be found by subtraction. Means and estimates rest on at least 30 units per group | Rule of the brief |
| M7-13 | Who sees it | Analysts and reviewers, through one route and one tab; each view is logged. Not decision-makers, not administrators | A decision-maker receives what a reviewer validated. No review step exists for these estimates, so they do not reach that role |
| M7-14 | Synthetic demonstration | The generator of the second pack writes employment records and a waiting list from a separate random stream (the three earlier files are byte-identical). It plants a gain that differs by profile, a selection on recorded characteristics, and a gap that no file records. On 900 units: raw difference +2.18 months, matched +1.74, difference in differences +1.26, for a planted gain of about 1.3. A test checks that order and that the difference in differences is within 0.3 of the planted gain | The demonstration shows why one design is not enough, on data where the truth is known. On real data nobody knows which assumption holds |

Superseded: M7-1, M7-2 and M7-13 (separation, label, who sees estimates) no longer describe how PoliSight reports effects. Since milestone 10, effects are impact findings (`docs/SPEC_PHASE2.md`, sections 5 and 20). The module itself stays separate until milestone 10b moves its difference in differences.

Not delivered in milestone 7: more than one period before entry and a pre-trend test; staggered-entry estimators; a propensity-score or regression adjustment; sensitivity analysis for unrecorded differences; a review workflow for the design; the note as Word or PDF; estimates for a second outcome in the tab's summary (the design computes every declared outcome, the conditions table describes the first).
