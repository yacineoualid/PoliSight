# PoliSight phase 2: specification

Status: approved by the author with the proposed defaults of section 17 (all seventeen questions). Decisions taken while building each milestone are recorded from section 18 on; where one differs from the text above it, the later section says so.

Scope: `docs/PROJECT_BRIEF_2.md`. `docs/SPEC.md` stays the specification of phase 1 and remains valid except where section 12 of this document changes it. Other documents cite its sections as "P2 section n".

Reading order: section 1 says what was read and what was checked; sections 2 to 7 are the foundations (milestone 8); 8 is the advisor (9); 9 the estimators (10 and 11); 10 simulation and value for money (12); 11 documents and qualitative material (13); 12 the rule changes; 13 the language layer; 14 the interface (14); 15 verification; 16 milestones; 17 open questions.

---

## 1. What this specification rests on

Read in this session: `docs/PROGRESS.md`, `docs/SPEC.md` (all sections, 14 to 20 for the decisions taken), `CLAUDE.md`, and the code that phase 2 extends: `core/pack.py`, `core/registry.py`, `findings/model.py`, `validation/filters.py`, `analysis/pipeline.py`, `counterfactual/`, `disclosure/gate.py`, `llm/{evidence,lint,guardrails,schema}.py`, `store/db.py`, `jobs/queue.py`, the tests of the rules (`tests/test_cli_and_rules.py`, `tests/test_generality.py`).

Checked in this session, not from memory: the licence, version and dependencies of every library named in section 9, read from the package index, and the presence of the modules this specification relies on, read from the downloaded archives (nothing was installed or run):

| Library | Version seen | Licence | What was confirmed in the archive |
|---|---|---|---|
| statsmodels | 0.15.0 | BSD-3-Clause | `statsmodels.treatment.TreatmentEffect` with `ra`, `ipw`, `aipw`, `aipw_wls`, `ipw_ra`; `stats.power`; `stats.multitest`; `tsa.statespace.sarimax` |
| pyfixest | 0.70.1 | MIT | `pyfixest.did` with `did2s`, `saturated_twfe`, `lpdid`, `twfe`; randomisation inference (`ritest`) |
| wildboottest | 0.3.2 | MIT | wild cluster bootstrap; needs numba (BSD) |
| pysyncon | 1.7.0 | MIT | `synth`, `augsynth`, `robust`, `penalized`, `inference` |
| pypdf | 7.4.2 | BSD-3-Clause | text extraction from PDF |
| rdrobust, rddensity | 2.1.2, 3.0 | GPL-3.0-only | not usable as dependencies of an MIT product: development-only references, see section 9.10 |
| differences, scpi-pkg | 0.3.0, 4.0.0 | GPL-3.0 | same |
| csdid | 0.4.5 | MIT declared, Apache classifier | declares `twine` and a pinned `drdid` as run-time dependencies: not adopted |
| doubleml, econml, dowhy | | BSD or MIT | dependencies too heavy for an on-premise image (optuna, plotly, lightgbm, shap, cvxpy): not adopted |

Not checked, and to be checked in the milestone that adopts each library: the behaviour of each function on our data shapes, cluster-robust inference in `TreatmentEffect`, determinism under a seed, and support of Python 3.11 to 3.13 by every transitive package. Section 9 names the fallback where a check could fail.

State of the baseline, unchanged by this session: the three checks under "Waiting for the author" are still open, so the engine is verified against the thesis scripts on synthetic data only. Replication mode, the oracle tests and the files they compare are not touched by any milestone of phase 2 (section 15.1).

---

## 2. Principles of phase 2

1. A question first, then a method. The unit of work is the evaluation question; a method is run because a question in the plan needs it.
2. Feasibility is decided by rules, not by a model. The advisor is a decision table over declared facts and counted data. The language model fills forms and explains; it decides nothing.
3. An effect exists only as an impact finding. It carries its estimand, design, assumptions, diagnostics and uncertainty, and it reaches a decision-maker only after a reviewer accepts it.
4. A result that fails its diagnostics stays visible, marked not credible, and supports nothing.
5. What is declared in advance is separated from what was explored. The plan is locked before outcomes are analysed; anything else is a deviation or exploratory, and is printed as such.
6. The engine stays free of case vocabulary. A method is generic; what is specific to a policy is in a pack.
7. Everything of phase 1 that is not explicitly changed still holds, and its tests still pass.

---

## 3. Study model

### 3.1 Pack schema version 2

`schema_version: 2` adds four sections to the pack: `policy`, `datasets`, `evaluation`, `designs`. Everything else keeps its meaning.

Migration. `load_pack` accepts versions 1 and 2. A version 1 file is upgraded in memory by `core/migrate.py::upgrade_pack(raw) -> raw` and is never rewritten on disk:

| Version 1 | Version 2 equivalent built in memory |
|---|---|
| `sources`, `linkage`, `features`, `study_table` | one dataset `study` of shape `unit_cross_section`, entity `unit`, built exactly as today |
| `policy_context` | `policy.objectives`, `policy.instruments`, `policy.actors`, `policy.jurisdiction`; `policy.assignment.mechanism: undeclared` |
| `cohort.variable` | role `entry_period` on that variable |
| `equity_dimensions` | role `equity_dimension` |
| `counterfactual:` | a comparison dataset and a `designs` entry (section 3.5), from milestone 10 |
| nothing | `evaluation` empty: the study has no declared question and runs the exploratory method only, as today |

Tests: both shipped packs load as version 1 and give a `content_hash`, a run identifier and artefacts identical to those of phase 1 (the determinism and oracle tests are the proof). `polisight pack upgrade --pack <dir> --out <dir>` writes the version 2 file for an author who wants to extend a pack; it is optional.

### 3.2 `policy`: the intake

```yaml
policy:
  title: {en: "...", fr: "..."}
  summary: {en: "..."}                 # what the policy is, in a few sentences
  kind: programme | regulation | tax_or_transfer | investment | information | service
  applies_to:
    level: unit | place | everyone     # who or what is treated
    entity: {id: firm, label: {en: "firm"}}       # or the place level: district, region
    eligibility: {text: {en: "..."}, rule: <rule, section 10.1> | null}
  timing:
    announced: 2023-01-15 | null
    start: 2023-07-01
    phases: [{id: p1, start: 2023-07-01, covers: {text: "..."}}]
    end: null
  assignment:
    mechanism: randomised | threshold | phased_rollout | application_and_selection
               | place_based | universal | undeclared
    randomisation: {level: unit | cluster, stratified_by: [...]}        # when randomised
    threshold: {running_variable: income, cutoff: 12000, side: below, compliance: full | partial}
    rollout: {level: place | unit, order_decided_by: lottery | criteria | convenience | unknown}
    selection: {criteria_recorded: true, scores_recorded: false}
  objectives: [{id: O1, text: {en: "..."}}]
  intended_outcomes: [{id: Y1, text: {en: "..."}, direction: increase | decrease, objective: O1}]
  costs:
    currency: DZD
    price_year: 2024
    items: [{id: c1, label: {en: "..."}, kind: budget | compliance | opportunity,
             by_year: {2023: 1200000, 2024: 1500000}, source: {text: "...", document: D-0003 | null}}]
  concurrent_events: [{date: 2023-09-01, text: {en: "..."}}]            # listed as limits by time-based designs
  actors: [...]
  jurisdiction: DZ
```

Rules: every field is declared by the evaluator; `undeclared` is a valid value and the advisor treats it as "unknown", never as a guess. Dates are ISO dates. Text entered here is policy description, not personal data, and may enter evidence packs.

### 3.3 `datasets`: declared shapes

Each dataset names its shape, its entity and the roles of its variables. A dataset is built from one or more `sources` with the existing ingestion, cleaning and linkage vocabulary.

| Shape | One row is | Required roles | Typical use |
|---|---|---|---|
| `unit_cross_section` | a unit | `unit_id` | exploratory structure, matching, regression discontinuity, simulation |
| `unit_panel` | a unit in a period | `unit_id`, `period` | difference in differences, staggered entry |
| `place_panel` | a place in a period | `place_id`, `period` | synthetic control, difference in differences on places |
| `time_series` | a period | `period` | interrupted time series |
| `survey` | a respondent | `unit_id`, `weight` | weighted description, outcomes for a design |
| `event_log` | an event of a unit | `unit_id`, `timestamp`, `event_type` | timing of entry and exit; aggregated to a panel by a declared rule |
| `document_corpus` | a document | none | evidence library |
| `qualitative_corpus` | a contribution | `contribution_id` | coding and themes |

Roles of variables (added to the six of phase 1): `unit_id`, `place_id`, `period`, `timestamp`, `event_type`, `treatment` (0/1 or dose), `treatment_start` (first treated period; empty for never treated), `outcome`, `running_variable`, `cluster`, `stratum`, `weight`, `cost`, `covariate` (measured before treatment), `cell_count` (section 3.6), `respondent_group`. A variable has one role per dataset; `outcome` variables also carry `measured: before | after | both` or are read by period in a panel.

```yaml
datasets:
  outcomes:
    shape: place_panel
    entity: {id: district, kind: place}           # place | organisation | person
    disclosure: public_aggregate                  # unit_records | derived_aggregate | public_aggregate
    publication: {text: "Regional statistical yearbook, table 4.2", document: D-0007}
    sources: [yearbook]
    period: {variable: year, frequency: year}     # year | quarter | month | week | day
    roles:
      place_id: district
      treatment_start: regulation_year
      outcome: [pm10_mean]
      covariate: [population, vehicles_per_1000]
```

Validation at load: required roles present; `period` values regular for the declared frequency (gaps counted and reported, never filled silently); in a panel, one row per entity and period; a `treatment` that switches off after switching on is reported, and the designs that assume absorbing treatment become "not feasible" for that dataset.

A study with no beneficiary list is a pack whose datasets hold no `unit_cross_section`: the preparation engine then has no population source, the exploratory method is "not applicable" (the registry says so, section 4), and the study still runs.

### 3.4 `evaluation`

Theory of change, questions, indicators and the matrix: section 6.

### 3.5 `designs`

What a method needs beyond roles: the comparison pool of milestone 7, the donor pool rules of a synthetic control, the covariates of a matching. One entry per intended design, keyed by the method identifier; the fields are that method's parameter schema (section 4). The version 1 `counterfactual:` section becomes:

```yaml
datasets:
  comparison: {shape: unit_cross_section, role_in_study: comparison_pool, store: never, sources: [waiting_list], ...}
designs:
  - method: impact.matching
    comparison: comparison
    covariates: [gender, territory, age_at_entry, education_ord, months_unemployed]
    exact: [gender]
    binned: {age_at_entry: 2, education_ord: 2, months_unemployed: 2}
```

`store: never` keeps rule M7-6: a comparison pool of people who did not enter the programme is read in memory and only aggregates are written.

### 3.6 Inputs that are already aggregates

The minimum cell rule protects persons and organisations behind a figure. An input that is already an aggregate has no row per unit, so the gate needs to know what each row rests on. Every dataset declares `disclosure`:

| Value | Meaning | What the gate does |
|---|---|---|
| `unit_records` | rows are units (default; every phase 1 dataset) | as today: every count and every statistic under the minimum cell is withheld, with complementary withholding |
| `public_aggregate` | figures already published by an authority; `publication` is required | values are shown as published, with the reference. The gate checks nothing on the input values, because it cannot unpublish them. Named territories may appear in outputs. Derived statistics (differences, model estimates) are released |
| `derived_aggregate` | aggregates computed by the organisation from its own unit records, not published | a `cell_count` role is required: the number of units behind each row. Rows under the minimum cell are dropped at ingestion and counted in the journal; any output that shows a row shows it only when its count passes. Without `cell_count` the dataset is refused |

Further rules:

- The entity kind decides whether a row can be named. `place` rows may be named in outputs. `organisation` and `person` are units: a panel of schools or firms is a `unit_panel`, protected as unit records, and the rule against labelling units applies to it. Declaring a firm as a "place" is refused when `entity.kind` is not `place`.
- A territory with very few inhabitants can still identify people. A `place_panel` may declare a `population` role; places under `privacy.min_place_population` (default: not set; asked in Q3) are merged or withheld like small categories.
- Differencing between a public aggregate and an internal table is not searched for, as for tables in phase 1 (M3-9). The limit is stated in the methods annex.
- The decision and its test (`pytest -m disclosure` on the three new packs) belong to milestone 8.

### 3.7 Storage zones with the new shapes

Zones A, B and C keep their meaning. Unit panels, surveys and event logs are zone A. Public aggregates are stored in zone B (they are not personal data, but they have not passed the gate). The evidence library is a zone of its own, `library/`, readable by analysts and reviewers; passages cited in an accepted answer are zone C. Qualitative material is zone A; its themes and counts are zone C after the gate; its quotations never leave zone A.

---

## 4. Method modules and the registry

### 4.1 Interface

A method is a Python object that declares what it is and runs on a context. The declaration is data: the advisor, the interface and the documentation read it without running anything.

```python
@dataclass(frozen=True)
class Requirement:
    shape: Shape                                   # a dataset shape of section 3.3
    roles: frozenset[str]                          # roles that must be present
    optional_roles: frozenset[str] = frozenset()
    minimums: Mapping[str, int] = {}               # named counts, e.g. {"treated": 30, "pre_periods": 2}

@dataclass(frozen=True)
class Assumption:
    id: str                                        # e.g. "parallel_trends"
    text: Mapping[str, str]                        # en, fr
    testable: Literal["no", "partly"]              # never "yes": a passed test does not prove it
    probed_by: tuple[str, ...] = ()                # diagnostic ids

@dataclass(frozen=True)
class Diagnostic:
    id: str                                        # e.g. "pre_trend_joint_test"
    text: Mapping[str, str]
    threshold: Mapping[str, float]                 # e.g. {"p_value_min": 0.10}
    on_fail: Literal["not_credible", "warning"]
    filter: Literal["statistical", "robustness"]   # which filter it feeds (section 5.3)

@dataclass(frozen=True)
class MethodSpec:
    id: str                                        # "impact.rd", "structure.exploratory"
    version: str
    family: Family                                 # descriptive | impact | simulation | cost | document | qualitative
    title: Mapping[str, str]
    answers: frozenset[QuestionType]               # section 6.2
    requires: tuple[Requirement, ...]              # alternatives: any one suffices
    assignment: frozenset[str]                     # mechanisms under which the design is defensible
    estimand: Mapping[str, str] | None             # impact methods: what is estimated, for whom
    assumptions: tuple[Assumption, ...]
    diagnostics: tuple[Diagnostic, ...]
    finding_kinds: frozenset[str]
    limits: tuple[str, ...]                        # limit ids it can raise
    parameters: type[BaseModel]                    # pydantic model: the method's section of `designs`
    needs_locked_plan: bool

class Method(Protocol):
    spec: MethodSpec
    def feasibility(self, facts: Facts) -> list[Verdict]: ...     # rows of the advisor's table for this method
    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult: ...
```

`MethodContext` gives a method: the datasets it declared, restricted to the roles it declared (a method cannot read a column it did not ask for); the seed; the minimum cell; a `FindingFactory` that builds statistics through the existing `StatisticBuilder`, so the minimum cell rule cannot be skipped; a journal; a directory `results/<method id>/` and no other. `MethodResult` holds findings, tables for the gate (each with its `TableRule`), diagnostics with their values and verdicts, and limits.

### 4.2 Registry

`polisight.methods.registry` holds the built-in methods and discovers plug-ins through the entry-point group `polisight.methods`. A plug-in is an installed Python distribution that exposes a `Method`. The registry refuses: a duplicate identifier; a spec with an impact family and no estimand, assumption or diagnostic; a finding kind not in the closed list of section 5.1; a method whose `feasibility` returns a verdict without a reason.

The run registry records, for each method used, its identifier, version and the distribution that provides it. A plug-in is code that the administrator chose to install; PoliSight does not sandbox it. What the engine guarantees is narrower and is tested: a method reaches data only through its context, writes only in its directory, and its findings pass through the same gate as every other. `docs/PLUGINS.md` (milestone 14) says this in those words.

A reference plug-in lives under `examples/plugin_method/` with its own `pyproject.toml`. The generality test installs it in a temporary environment and checks that it is listed, advised and run with no change to the engine.

### 4.3 The existing analysis as the first method

`structure.exploratory` wraps `analysis.pipeline.analyse` without changing it: same inputs, same files at the same paths under `results/`, same findings and identifiers. Its spec: family `descriptive`; answers "who does the policy reach" (section 6.2); requires `unit_cross_section`; no estimand; `needs_locked_plan: false`. `polisight analyse` keeps its behaviour and becomes a shortcut for `polisight run --method structure.exploratory`. The oracle and determinism tests run unchanged against it, and a new test compares the artefact hashes of the wrapped and unwrapped calls.

### 4.4 Layout

```
src/polisight/
  methods/            registry, MethodSpec, MethodContext, Facts (no estimator here)
  evaluation/         theory of change, questions, matrix, analysis plan
  advisor/            decision table, minimum detectable effect
  impact/             one module per design, shared inference and diagnostics
  simulation/         rule language, what-if simulation
  economics/          costs, discounting, cost-effectiveness, cost-benefit
  library/            documents: extraction, passages, index, retrieval
  qualitative/        codebook, coding, agreement, themes
  counterfactual/     removed in milestone 10 (its code moves to impact/ and advisor/)
```

All of it is below the line of `docs/SPEC.md` section 4.1: no import of `api`, `jobs` or `store`, no network client (the existing test is extended to the new packages). The embeddings client of `library/` goes through `llm.client` and the egress guard.

---

## 5. Findings and validation

### 5.1 Finding schema version 2

Added fields; every version 1 finding is read as `family: descriptive` with the new fields empty, and version 1 files are not rewritten.

```json
{
  "schema_version": 2,
  "family": "descriptive | impact | diagnostic | simulation | cost | document | qualitative",
  "method": {"id": "impact.did", "version": "1.0.0"},
  "questions": ["EQ3"],
  "plan": {"status": "prespecified | exploratory | deviation", "role": "primary | secondary | subgroup | none",
           "plan_hash": "...", "deviation": "DV-002 | null"},
  "status": "candidate | validated | rejected | artefact | not_credible",
  "impact": {
    "estimand": {"name": "ATT", "text": {"en": "..."}, "population": {"en": "..."}, "period": {"from": "2023", "to": "2025"},
                 "outcome": "pm10_mean", "unit_of_effect": "µg/m³"},
    "design": {"id": "impact.did", "label": {"en": "difference in differences with several periods"}},
    "estimate": "F-0031.s1",
    "uncertainty": {"interval": ["F-0031.s2", "F-0031.s3"], "level": 0.95, "standard_error": "F-0031.s4",
                    "inference": {"method": "wild cluster bootstrap", "clusters": 14, "level_of_assignment": "district"},
                    "p_value": "F-0031.s5", "adjusted_p_value": null, "adjustment": null},
    "assumptions": [{"id": "parallel_trends", "testable": "partly", "probed_by": ["pre_trend_joint_test"]}],
    "diagnostics": [{"id": "pre_trend_joint_test", "value": 0.41, "threshold": {"p_value_min": 0.10},
                     "verdict": "pass | fail | not_applicable", "finding": "F-0032"}],
    "sensitivity": {"robustness_value": "F-0031.s6", "text": {"en": "..."}},
    "reference_estimates": [{"label": {"en": "two-way fixed effects, shown as a reference"}, "estimate": "F-0031.s7"}],
    "minimum_detectable_effect": "F-0031.s8"
  }
}
```

New kinds (closed list, extended only with the engine): `impact_estimate`, `impact_subgroup`, `design_diagnostic`, `simulation_result`, `cost_result`, `document_evidence`, `qualitative_theme`. The twelve kinds of phase 1 are unchanged.

Rules, each with a test:

- An `impact_estimate` without estimand, design, at least one assumption, at least one diagnostic and an interval is refused by the model, whoever builds it.
- A descriptive finding has no `impact` block. Its statement comes from a descriptive template, and the wording linter treats it as before.
- `status` is resolved by `resolve_status`, extended: any diagnostic with `on_fail: not_credible` that fails gives `not_credible`, whatever the reviewer says. A reviewer can reject a credible finding; nobody can validate a non-credible one.
- A `not_credible` finding is exported, shown in the interface and in the report with its failed diagnostic, never in the decision-maker's list of validated findings, never citable by a recommendation, and never the source of an effect in a cost analysis. The same holds for `method_artefact`, as today.
- Every number is still a `statistics` entry with an identifier. An interval, a p-value and a diagnostic value are statistics.
- Statements are still written by deterministic templates. The template of an impact estimate always contains the estimand, the design label and the interval.

### 5.2 Minimum cell for model-based results

| Result | Rule |
|---|---|
| Estimate from unit records | at least 30 units in each arm used by the estimate (as `MIN_ARM` today); the counts are statistics and pass the gate |
| Event-study coefficient | at least the minimum cell of treated units observed at that event time; otherwise the period is pooled with its neighbour or withheld |
| Subgroup estimate | at least 30 per arm inside the subgroup, else withheld with the reason |
| Regression-discontinuity estimate | at least 30 units inside the bandwidth on each side |
| Balance and overlap tables, density histograms | cells under the minimum are withheld with complementary withholding; histograms use bins that hold at least the minimum |
| Estimate from public aggregates | no unit count applies; the number of places and periods is reported |
| Leave-one-out and placebo tables of a synthetic control | rows are territories of a public aggregate and may be named; with `derived_aggregate` they follow `cell_count` |
| Themes, codes | counted in contributions, not in passages; withheld under the minimum |

### 5.3 The four filters, by family

The names of the filters do not change. What each one checks does.

| Family | Statistical | Robustness | Interpretability | Expert |
|---|---|---|---|---|
| Descriptive (phase 1) | as today | as today | as today | as today |
| Impact | the design's validity diagnostics pass (pre-trend, density, balance, overlap, pre-period fit); the sample minimums hold; inference matches the level of assignment | the estimate keeps its sign and stays inside the primary interval under the declared variations (bandwidth, donor pool, specification, leave-one-out, placebo); sensitivity to an unrecorded difference is reported | the estimand, population and period are stated; the effect is in the unit of the outcome; the estimate is compared with the minimum detectable effect | a reviewer goes through the design's checklist (section 9.11) and accepts, amends the reading or rejects |
| Design diagnostic | computed on enough units; the test is the one registered for the design | not assessed | the reading sentence says what a pass does not prove | accepted with the estimate it belongs to |
| Simulation | every rule term resolves to a recorded variable; the population needed by the rule is covered, or the uncovered part is stated | results under the declared uncertainty of inputs (take-up, measurement) | static: no behavioural response, said in the statement | reviewer |
| Cost | every cost item has a source; every effect comes from a validated impact finding or is a labelled assumption | probabilistic sensitivity: share of draws in which the conclusion holds; break-even effect | price year, discount rate, horizon and perspective stated | reviewer |
| Document | every claim cites a passage that exists and contains the quoted words | not assessed | the passage is shown with its document and location | reviewer |
| Qualitative | agreement between model coding and a human-coded sample at or above the threshold; counts at or above the minimum cell | stability of the coding over a second seeded pass | codes come from the approved codebook | reviewer |

A failed statistical or robustness filter with `on_fail: not_credible` gives `not_credible` (impact, cost, qualitative) and `rejected` for the phase 1 kinds, as today.

### 5.4 Evaluation functions

The four functions of phase 1 (allocation, steering, vigilance, accountability) stay on descriptive findings. Findings of the other families are organised by evaluation question and criterion (section 6); a function may be added but is not required.

---

## 6. Evaluation framework

### 6.1 Theory of change

```yaml
evaluation:
  theory_of_change:
    nodes:
      - {id: I1, level: input, text: {en: "..."}}        # input | activity | output | outcome | impact
      - {id: Y1, level: outcome, text: {en: "..."}, indicator: IND2}
    links: [{source: I1, target: A1, assumption: {en: "..."}}]
    external_factors: [{text: {en: "..."}}]
```

Validated as a directed acyclic graph whose levels do not go backwards. Drawn in the interface and in the report as a layered diagram (own SVG, as for the charts).

### 6.2 Questions

```yaml
  questions:
    - id: EQ3
      criterion: effectiveness        # relevance | coherence | effectiveness | efficiency | impact | sustainability
      type: effect_on_outcome         # closed list below
      text: {en: "Did the regulation lower particulate concentration in the regulated districts?"}
      nodes: [Y1]
      primary_outcome: IND2
      secondary_outcomes: [IND3]
      subgroups: [{by: segment}, {by: territory_type}]     # declared here or exploratory
```

Question types, the vocabulary that methods declare in `answers`:

| Type | Typical criterion | Answered by |
|---|---|---|
| `reach_and_structure`: who does the policy reach, how do they group | relevance | `structure.exploratory` |
| `targeting`: does it reach those it intends to | relevance, coherence | exploratory structure, simulation |
| `consistency_with_rules`: what do the texts require, do they agree | coherence | documents |
| `implementation`: was it delivered as planned, to whom, when | effectiveness | descriptive methods, documents, qualitative |
| `effect_on_outcome`: did an outcome change because of the policy | effectiveness, impact | impact designs |
| `effect_heterogeneity`: for whom | impact | impact designs with declared subgroups |
| `rule_change`: what would another rule do | relevance, efficiency | simulation |
| `value_for_money`: cost against effect | efficiency | cost-effectiveness, cost-benefit |
| `perception_and_experience`: what do participants and stakeholders say | relevance, sustainability | qualitative |
| `persistence`: do effects last | sustainability | impact designs over later periods, event study |

### 6.3 Indicators and the evaluation matrix

An indicator names a variable of a dataset (or a rate built by the existing derivation vocabulary), its unit, its direction and the node it measures. The matrix is derived, never typed twice: one row per question and indicator, with the dataset, the method chosen in the plan, the advisor's verdict, and the findings produced. A row with no feasible method is printed as "cannot be answered with the data declared", with the advisor's reason. The matrix is an export (`exports/evaluation_matrix.csv`), a view, and the table of contents of the report.

### 6.4 Analysis plan

The plan records, for each question: the method, the dataset, the primary outcome, secondary outcomes, declared subgroups, the method's parameters (the `designs` entry), the multiple-testing rule, the significance level and the decision rules the diagnostics will apply.

```json
{
  "schema_version": 1,
  "study": "...", "pack": {"id": "...", "version": "...", "hash": "..."},
  "entries": [{"question": "EQ3", "method": "impact.did", "dataset": "outcomes", "primary_outcome": "IND2",
               "secondary_outcomes": ["IND3"], "subgroups": [{"by": "segment"}], "parameters": {...},
               "alpha": 0.05, "multiplicity": "holm"}],
  "lock": {"hash": "<sha256 of the canonical JSON of everything above>", "at": "2026-12-20T10:12:00Z", "by": "analyst-id"}
}
```

Rules:

- Locking computes the hash over the canonical JSON of the plan and stores hash, time and author: in the database for the web application, in `plan.lock.json` for the command line (`polisight plan lock`). A locked plan is never edited; an amendment is a new plan that names its parent, with a reason, and the report prints the history.
- A method with `needs_locked_plan: true` (every impact, simulation and cost method) refuses to run without a lock whose hash is passed to the run. The hash is part of the run registry and of the run identifier. Runs of version 1 packs have no plan and keep the identifier formula of phase 1.
- What "before outcomes are analysed" means in practice, and how it is enforced: before the lock, the engine serves outcome variables measured after the start of the policy to no method except `structure.exploratory`, whose behaviour phase 2 does not change (it reads block C today). The advisor and the power calculation read counts, covariates and outcomes before the start only; where no outcome before the start exists, the variance used for the minimum detectable effect is computed on the pooled outcome with the treatment column withheld from the calculation, and the output says so. A test attempts to read a post-start outcome through an unlocked context and expects a refusal.
- This guards the tool, not the analyst: someone who already saw the data elsewhere can still write a plan to fit. The report states the lock time and the date range of the outcome data, so a reader can see which came first.
- Deviations. A run whose method, outcome, subgroup or parameter is not in the locked plan is allowed and is recorded as a deviation (`DV-nnn`: what, why, who, when). Its findings carry `plan.status: deviation` or `exploratory`. The report has a section "Deviations from the analysis plan", printed even when empty.
- Multiplicity. One primary outcome per question. Secondary outcomes and declared subgroups are adjusted within the question by Holm's method (default) or Benjamini-Hochberg (`statsmodels.stats.multitest`); both the raw and the adjusted p-value are statistics. Anything not declared is labelled exploratory, carries no adjusted p-value and cannot be the basis of a recommendation.

---

## 7. Runs, commands, storage

- Run directory: `results/<method id>/` per method; the exploratory method keeps its present paths. `plan.lock.json` is copied into the run. `findings.json` holds all families.
- Commands added (each prints aggregates only): `polisight pack upgrade`, `polisight intake check`, `polisight advise`, `polisight plan lock | show | diff`, `polisight run --method <id>` (several allowed), `polisight methods list`, `polisight simulate`, `polisight cost`, `polisight library add | index | ask`, `polisight qual code | agreement`. `polisight counterfactual` is kept until milestone 10, then prints where its two parts went (`advise`, `run --method impact.matching`).
- Database: schema versions 2 to 6, one step per milestone that needs tables (plans and deviations; advisor snapshots; impact reviews with checklist answers; documents and passages; codebooks and coding decisions; recommendations and their history). Each step is a forward migration in `MIGRATIONS`, tested from every earlier version on SQLite and PostgreSQL, as `SchemaError` is today.
- Determinism: every resampling procedure takes its seed from the run seed and the method identifier. Thread counts are fixed where a library's result depends on them. The determinism test covers every new artefact; the boundary of `docs/SPEC.md` section 10.1 (same platform, same locked versions) applies.

---

## 8. Design advisor

### 8.1 Inputs: facts

The advisor reads only declared facts and counts. `advisor.facts(pack, data) -> Facts` computes them; the table below is a pure function of `Facts`, so each row is a unit test with a hand-built `Facts`.

| Fact | Source |
|---|---|
| `mechanism`, `compliance`, `rollout.order_decided_by`, `selection.criteria_recorded`, `announced`, `start`, `concurrent_events` | intake |
| shapes present, roles present per dataset | `datasets` |
| `n_treated`, `n_comparison`; `clusters_treated`, `clusters_comparison` when a `cluster` role exists | counted |
| `pre_periods`, `post_periods` relative to `start` or to each unit's `treatment_start` | counted |
| `entry_dates` (distinct `treatment_start`), `never_treated`, `not_yet_treated_at_last_entry`, `reversals` | counted |
| `outcome_after`, `outcome_before` (per outcome, per group) | counted |
| `covariates_before` (number declared with role `covariate`) | declared |
| `running_values_each_side` (distinct values), `n_each_side` in a pilot window of one standard deviation | counted |
| `treated_places`, `donor_places` (untreated throughout, complete series) | counted |
| `series_points_before`, `series_points_after`, `frequency`, `comparison_series` | counted |
| `costs_declared`, `documents`, `qualitative_contributions`, `codebook_approved` | declared, counted |

The thresholds are defaults in one module (`advisor/thresholds.py`), overridable in the pack under `advisor.thresholds`, printed with every verdict, and described in the output as conventions, not as proofs of validity.

### 8.2 The decision table

Verdicts: **F** feasible; **C** feasible on conditions (the conditions are listed); **N** not feasible (with the data or the fact that would change it). Rows are evaluated top to bottom within a design; the first that matches gives the verdict, and every later row that also matches adds its condition.

Randomised experiment (`impact.experiment`)

| Row | When | Verdict | Reason shown, and what would change it |
|---|---|---|---|
| E1 | `mechanism` is not `randomised` | N | Assignment was not random. Only a randomised pilot or phase, decided before roll-out, would change this |
| E2 | no outcome after the start for both arms | N | Needs the outcome after the start for assigned and non-assigned units |
| E3 | randomised by cluster and fewer than 10 clusters in an arm | C | Inference by randomisation test only; the minimum detectable effect is reported and is likely large |
| E4 | fewer than 30 units in an arm (unit randomisation) | N | Too few units for an estimate under the minimum cell rule |
| E5 | `compliance: partial` and treatment received not recorded | C | Only the effect of being assigned can be estimated |
| E6 | otherwise | F | |

Matching and weighting (`impact.matching`)

| Row | When | Verdict | Reason |
|---|---|---|---|
| M1 | `mechanism` is `universal`, or no comparison units | N | Nobody to compare with. Needs records of units that did not enter: applicants not selected, a waiting list, an eligible population |
| M2 | `covariates_before` is 0 | N | Needs characteristics recorded before entry for both groups |
| M3 | no outcome after entry for both groups | N | Needs the outcome after entry for both groups |
| M4 | fewer than 30 units in a group | N | Too few units |
| M5 | `mechanism` is `threshold` and the running variable is recorded | C | A regression discontinuity uses the rule itself and is preferred (row R3 or R4) |
| M6 | `selection.criteria_recorded` is false | C | Selection used information the data do not hold: the main assumption is doubtful; the sensitivity analysis is decisive |
| M7 | otherwise | C | Always on condition: selection on recorded characteristics cannot be tested |

Difference in differences (`impact.did`), units or places

| Row | When | Verdict | Reason |
|---|---|---|---|
| D1 | no comparison group, or `mechanism` is `universal` | N | Needs units or places not covered, observed over the same periods |
| D2 | no outcome before the start for both groups | N | Needs the same outcome before and after |
| D3 | `reversals` > 0 | N | Treatment switches off for some units; the design assumes it does not |
| D4 | `entry_dates` > 1 | N | Several entry dates: use the staggered design (rows G) |
| D5 | `pre_periods` is 1 | C | Parallel trends cannot be probed with one period before |
| D6 | fewer than 10 treated clusters, or fewer than 30 clusters in all | C | Inference by wild cluster bootstrap or randomisation test, named in the output |
| D7 | one treated place | N | Use the synthetic control (rows S) |
| D8 | `announced` earlier than `start` | C | Periods between announcement and start are excluded from the reference period, or anticipation is declared absent |
| D9 | otherwise | C | Always on condition: parallel trends is an assumption; a passed pre-trend test does not prove it |

Staggered entry (`impact.staggered`)

| Row | When | Verdict | Reason |
|---|---|---|---|
| G1 | `entry_dates` < 2 | N | One entry date: use difference in differences |
| G2 | no panel (`unit_panel` or `place_panel`) with `treatment_start` | N | Needs each unit's first treated period and outcomes by period |
| G3 | `reversals` > 0 | N | As D3 |
| G4 | no never-treated units and no period in which a later cohort is still untreated | N | No untreated comparison at any time |
| G5 | no never-treated units | C | Effects are identified only until the last cohort enters; later periods are not reported |
| G6 | `rollout.order_decided_by` is `lottery` | C | The order was random: stated as the stronger basis; the same estimator applies |
| G7 | `rollout.order_decided_by` is `criteria` or `unknown` | C | Early and late entrants may differ in trends; the event-study pre-periods are the check |
| G8 | otherwise | C | As D9 |

Regression discontinuity (`impact.rd`)

| Row | When | Verdict | Reason |
|---|---|---|---|
| R1 | `mechanism` is not `threshold`, or no `running_variable` | N | Needs a rule with a cut-off and the score that was compared with it, for units on both sides |
| R2 | fewer than 30 units on a side in the pilot window | N | Too few units near the cut-off |
| R3 | `compliance: full` | C | Sharp design. The effect is local to units near the cut-off |
| R4 | `compliance: partial` and treatment received recorded | C | Fuzzy design: effect for units whose treatment follows the rule, near the cut-off |
| R5 | `compliance: partial` and treatment received not recorded | C | Only the effect of eligibility at the cut-off |
| R6 | `running_values_each_side` < 20 | C | Discrete score: local randomisation in a window around the cut-off replaces the local linear fit |
| R7 | another rule declared at the same cut-off (`concurrent_events` or `threshold.shared_with`) | C | The estimate is the joint effect of all rules that change at the cut-off |

Synthetic control (`impact.synthetic_control`)

| Row | When | Verdict | Reason |
|---|---|---|---|
| S1 | no `place_panel` (or panel of large aggregates) | N | Needs the outcome by place and period |
| S2 | `treated_places` is 0, or `mechanism` is `universal` | N | No untreated place exists |
| S3 | `donor_places` < 5 | N | Too few untreated places to build a comparison |
| S4 | `pre_periods` < 8 | N | Too few periods before to judge the fit |
| S5 | `donor_places` < 19 | C | A placebo p-value under 0.05 cannot be reached with this many donors; the rank is reported as it is |
| S6 | `treated_places` > 5 | C | Many treated places: difference in differences on places is the main design; synthetic control is run per place as a complement |
| S7 | otherwise | C | Always on condition: no interference with donors, no other shock specific to the treated place |

Interrupted time series (`impact.its`)

| Row | When | Verdict | Reason |
|---|---|---|---|
| I1 | no series of the outcome by period | N | Needs the outcome at regular intervals before and after |
| I2 | `series_points_before` < 12, or `series_points_after` < 3 | N | Too few points. With a seasonal frequency, two full cycles before are needed to model seasonality |
| I3 | seasonal frequency and fewer than two full cycles before | C | Seasonality cannot be modelled; stated as a limit |
| I4 | `concurrent_events` inside the window | C | Other events at the same time cannot be separated; each is listed in the finding |
| I5 | a `comparison_series` exists | C | Controlled interrupted series: preferred, the comparison series absorbs common shocks |
| I6 | otherwise | C | Always on condition: nothing else changed at that date, and the earlier trend would have continued |

Other methods

| Row | Method | When | Verdict |
|---|---|---|---|
| X1 | `structure.exploratory` | a `unit_cross_section` with at least the units needed by the pack's settings | F; else N: "no unit-level registry" |
| X2 | `simulation.rule_change` | unit records hold every variable of the current and the alternative rule | F when the data cover the population the alternative rule could reach; C when they hold current beneficiaries only ("who leaves" is answered, "who enters" is not); N when a rule variable is missing |
| X3 | `economics.cost_effectiveness` | costs declared | F when a validated impact finding exists for the outcome; C when the effect is an entered assumption; N without costs |
| X4 | `economics.cost_benefit` | X3 and a monetary value of the outcome declared with its source | as X3 |
| X5 | `library.documents` | at least one document | F |
| X6 | `qualitative.themes` | contributions at or above the minimum cell and an approved codebook | F; C before the agreement sample is coded; N under the minimum cell |

Plug-in methods add their own rows through `feasibility`. The advisor's tests iterate over the registry and require one test per row identifier.

### 8.3 Output

`advice.json`, a view, and a section of the report:

- by evaluation question: the designs that answer it, each with verdict, rows matched, conditions, and the data that would lift an N;
- "Questions that cannot be answered with the data declared", stated in plain words with the reason. This list is printed even when empty;
- when several designs are feasible for one question, an order of preference by strength of the assignment argument: experiment; discontinuity; staggered or difference in differences with a random order; difference in differences; synthetic control; interrupted series with a comparison series; matching and weighting; interrupted series alone. The order is a default that the analyst may override in the plan, with a reason that is recorded;
- the minimum detectable effect per feasible design.

### 8.4 Minimum detectable effect

At 80 % power and a two-sided 5 % level, in the unit of the outcome and in standard deviations:

| Design | Calculation |
|---|---|
| Experiment, matching | `(z_0.975 + z_0.80) × sqrt(σ² (1/n1 + 1/n0) × (1 − R²) × deff)`, with `deff = 1 + (m − 1) ρ` for clusters of mean size `m` and intra-cluster correlation `ρ` estimated on outcomes before the start; `R²` from covariates and the earlier outcome when present; for matching `n` is the effective sample after weighting |
| Difference in differences, staggered | the same with the variance of the change in the outcome, estimated on periods before the start (corrected in milestone 19: `docs/SPEC_PHASE4.md` section 13.1) |
| Discontinuity | the same on the units inside a pilot bandwidth, multiplied by the variance factor of a local linear fit with a triangular kernel at the boundary; for a fuzzy design divided by the jump in treatment |
| Synthetic control, interrupted series | by placebo: the 95th percentile of the absolute placebo effects (places or earlier dates) obtained on data before the start |

Each figure states its inputs and that it is an approximation. `statsmodels.stats.power` is used where it applies. The variance comes from outcomes before the start, or from the pooled outcome without the treatment column (section 6.4).

### 8.5 The language model in the advisor

Two tasks, neither of which can change a verdict: `intake_extraction` proposes intake fields from a pasted policy text, each with the span that supports it, and the evaluator confirms field by field; `advisor_explanation` rewrites the verdicts in plain language, and its claims must cite row identifiers that exist in `advice.json`. Without a model, the intake is typed and the explanation is the deterministic text of the rows.

---

## 9. Impact designs

Common to all: estimand, population and period are stated in the finding; inference is at the level at which the policy was assigned (the `cluster` role, or the place); every resampling is seeded; the outcome is analysed in its own unit; binary outcomes are analysed as differences in proportions (percentage points).

### 9.1 Inference rules

| Situation | Method | Source |
|---|---|---|
| Assignment at unit level, many units | heteroskedasticity-robust errors (HC2) | statsmodels |
| Assignment at cluster or place level, at least 30 clusters and 10 treated | cluster-robust errors (CR1) | pyfixest |
| Fewer clusters than that, at least 6 | wild cluster bootstrap, restricted null, Rademacher weights, Webb weights under 12 clusters; 9,999 draws | written in the engine and checked against wildboottest, or wildboottest itself (Q6) |
| Fewer than 6 clusters, or one treated place | randomisation (permutation) test over the assignment actually possible; reported as a p-value and, where the test can be inverted, an interval | pyfixest `ritest`; own permutation for synthetic control |
| Any design | the method used is written in `impact.uncertainty.inference` and in the statement | |

### 9.2 Randomised experiment

- Estimand: average effect of assignment (intention to treat) in the randomised population. With partial compliance and recorded receipt, also the effect on compliers, by the ratio of the two intention-to-treat effects, labelled as resting on the exclusion assumption.
- Estimator: difference in means with strata fixed effects; covariate adjustment with centred covariates interacted with assignment (Lin, 2013) when covariates are declared in the plan. Library: statsmodels (OLS), pyfixest for clustered designs.
- Diagnostics: balance of covariates (reported; imbalance in a true randomisation is chance, so it is a warning); differential attrition between arms (not credible above 10 percentage points, warning above 5; convention, Q8); a randomisation test as a check of the analytic p-value.
- Assumptions: assignment was random and followed; no interference between units; attrition unrelated to assignment.

### 9.3 Matching and weighting

- Estimand: average effect on participants (ATT), on the participants inside common support; the share inside support is part of the estimand statement.
- Estimators, all reported, one declared primary in the plan (default: doubly robust):
  1. coarsened exact matching: the code of milestone 7, unchanged;
  2. regression adjustment (outcome model fitted on comparison units, predicted for participants): `statsmodels.treatment.TreatmentEffect.ra(effect_group=1)`;
  3. inverse-probability weighting, logistic model of entry, normalised weights, trimming of estimated probabilities outside [0.05, 0.95]: `TreatmentEffect.ipw(effect_group=1)`;
  4. doubly robust for the ATT: outcome regression on comparison units plus weighting by the odds of entry, with standard errors from the influence function, clustered when a cluster role exists. `TreatmentEffect.aipw` targets the average effect in the whole population and takes no `effect_group`, so the ATT version is written in `impact/weighting.py` (about one hundred lines over statsmodels models) and tested against `TreatmentEffect.aipw` on the population effect and against planted truth.
- Specification: the covariates declared in the plan, main effects, no automatic selection. Declared before outcomes are seen.
- Diagnostics: standardised mean differences after adjustment (not credible above 0.25 on any declared covariate, warning above 0.10); overlap (not credible when fewer than half of the participants are inside support, warning under 80 %); balance on the earlier outcome when one exists (as M7-9); effective sample size.
- Sensitivity to unrecorded differences: the robustness value of Cinelli and Hazlett (2020), computed from the regression-adjustment estimate: the share of residual variance of both entry and outcome that an unrecorded characteristic would need to explain to bring the estimate to zero, and to make its interval include zero; shown next to the same shares for the strongest recorded covariate. Closed-form, written in `impact/sensitivity.py`, tested on synthetic data where the planted unrecorded gap has a known strength.
- Assumptions: selection on recorded characteristics; common support; no interference; same measurement in both groups.

### 9.4 Difference in differences with several periods

- Estimand: ATT over the declared post-periods; and by period since the start (event study).
- Estimator: unit (or place) and period fixed effects, treatment-by-period indicators with the last period before the start (or before the announcement, row D8) as reference. Library: pyfixest (`feols`).
- Diagnostics: joint Wald test of the coefficients before the start (not credible under p = 0.05, warning under 0.10); the largest earlier coefficient as a share of the estimate; the estimate after removing a linear trend fitted on earlier periods, as a reference estimate.
- Statement, always: "The earlier periods show no detectable difference in trends (p = …). This does not prove that trends would have stayed parallel."
- Not in this phase: bounds on violations of parallel trends (Rambachan and Roth). Listed in section 16 as a later plug-in.

### 9.5 Staggered entry

- Estimand: ATT by period since entry, and their average over the periods the plan declares; effects by entry cohort as a secondary table.
- Primary estimator: the two-stage estimator of Gardner (2022), `pyfixest.did.did2s`: unit and period effects are fitted on untreated observations only (never treated and not yet treated), then effects are estimated on the residualised outcome. Errors clustered at the level of assignment.
- Cross-check, reported: the cohort-by-period saturated regression (Sun and Abraham, 2021), `pyfixest` `saturated` event study. A disagreement between the two beyond their intervals is a robustness failure.
- Reference only: the two-way fixed-effects coefficient, labelled "reference, biased when effects differ between cohorts or over time", never the estimate of a finding.
- Diagnostics: event-study coefficients before entry (as 9.4); number of units by cohort and period (minimum cell); share of comparisons that come from not-yet-treated units.
- Fallback if `did2s` fails a milestone check (determinism, Python versions, clustering): the group-time estimator of Callaway and Sant'Anna written on the two-period doubly robust block of 9.3, with `csdid` or `differences` as a development-only reference.

### 9.6 Regression discontinuity

No permissively licensed, maintained implementation exists in Python: `rdrobust` and `rddensity` are GPL-3.0-only. The estimator is therefore written in `impact/rd.py` and checked against them as development-only references (section 9.10).

- Estimand: effect at the cut-off, for units near it. Sharp: effect of the rule. Fuzzy: effect of treatment for units whose treatment follows the rule, as the ratio of the jump in the outcome to the jump in treatment.
- Estimator: local linear regression on each side, triangular kernel, the same bandwidth on both sides.
- Bandwidth: mean-squared-error optimal, by the selector of Calonico, Cattaneo and Titiunik (2014) with its regularisation term. Tolerance against `rdrobust` fixed in the oracle test.
- Inference: robust bias-corrected interval with the bias bandwidth equal to the main bandwidth, which is the local quadratic fit at that bandwidth (Calonico, Cattaneo and Farrell, 2020, recommend it as a simple valid choice). The point estimate shown is the local linear one; the interval is the robust one and is centred on the bias-corrected estimate, and the output says so. Heteroskedasticity-robust (nearest-neighbour or HC2) or clustered variance.
- Diagnostics:
  - density of the running variable at the cut-off: McCrary (2008) test on binned counts with a local linear fit (not credible under p = 0.05). With a discrete score, a binomial test of the counts in the two values adjacent to the cut-off is reported instead, and named;
  - continuity of each declared covariate at the cut-off, same estimator, Holm-adjusted (not credible when any adjusted p is under 0.05);
  - bandwidth sensitivity at 0.5, 0.75, 1.5 and 2 times the bandwidth: robustness fails when the sign changes or the estimate leaves the primary interval at 0.75 or 1.5;
  - placebo cut-offs at the medians of each side (warning when significant);
  - donut: units within a declared distance of the cut-off removed, when heaping is declared;
  - fuzzy: the jump in treatment and its robust F statistic (not credible under 10).
- Discrete running variable (row R6): local randomisation (Cattaneo, Frandsen and Titiunik, 2015). The window is the largest symmetric window in which declared covariates are balanced; the estimate is a difference in means in the window with a permutation p-value. The estimand statement changes to "units within [a, b] of the cut-off". Standard errors clustered on the values of the score are not used (Kolesár and Rothe, 2018).
- Plot: binned means on each side with the fit, bins holding at least the minimum cell.

### 9.7 Synthetic control

- Estimand: effect on the treated place, by period after the start, and its average.
- Estimator: the classic synthetic control (Abadie, Diamond and Hainmueller, 2010): non-negative weights summing to one. Library: pysyncon (`Synth`). The predictors are the declared covariates and declared earlier values of the outcome (default: every earlier period's outcome when no covariate is declared, named as such).
- Donor pool rules, applied in order and each counted in the journal: untreated over the whole window; complete outcome series; not declared as exposed to spill-over (`designs.exclude_neighbours`) or to a similar policy; the plan may restrict the pool by declared characteristics, never by fit after seeing outcomes.
- Diagnostics:
  - fit before the start: `1 − MSPE / variance of the treated place's earlier outcome`. Not credible under 0.75; when that variance is near zero, root MSPE above 5 % of the mean is used instead (convention, Q9). A synthetic control that fails the fit is blocked: the effect series is not computed into a finding;
  - placebo in space: the same procedure for every donor; the rank of the treated place's ratio of root MSPE after to before gives the permutation p-value, over donors whose earlier MSPE is at most 5 times the treated place's (also shown at 2 and 20 times);
  - placebo in time: the start moved back to the middle of the earlier window; an "effect" before the true start is a failure;
  - leave-one-out: each donor with a positive weight removed in turn; robustness fails when the sign of the average effect changes;
  - weights: the donors and their weights are shown (territories of a public aggregate); a weight above 0.8 on one donor is a warning.
- Uncertainty: the permutation p-value and the range of leave-one-out estimates. No normal interval is printed, and the finding's `uncertainty.inference` says "placebo permutation over n donors". The linter's requirement to name "its interval" is met by the leave-one-out range together with the permutation p-value (section 13.2).
- Several treated places (row S6): one synthetic control per place, effects averaged, inference by permuting the set of treated places.
- Not in this phase: augmented and penalised variants (present in pysyncon; exposing them is a later decision).

### 9.8 Interrupted time series

- Estimand: change in level and in slope at the start, and the difference between the observed series and the projection of the earlier model, by period and cumulated.
- Estimator: segmented regression (level, trend, change in level, change in trend), with seasonal terms when the frequency is seasonal (indicator per season, or Fourier pairs under weekly and daily frequencies). Errors: Newey-West with a lag from the frequency; as a declared alternative, regression with ARMA errors (`statsmodels` SARIMAX), orders chosen by AICc on the earlier window only. With a comparison series: the same model on the difference (or with the comparison series as a regressor), declared in the plan.
- Diagnostics: Ljung-Box test on residuals (warning under 0.05, then the ARMA alternative becomes the primary if the plan allowed it); stability of the earlier trend (a placebo break at the middle of the earlier window: not credible when significant at 0.05); at least 12 points before; outliers flagged, never removed silently.
- A phase-in period can be declared (`designs.transition: {from, to}`) and is excluded from both segments.
- Limits raised always: every declared concurrent event inside the window, by date and text; "no comparison series" when there is none.

### 9.9 Subgroups

Declared in the plan (`subgroups`), estimated by restricting the design to each subgroup, with the minimums of section 5.2, Holm-adjusted within the question, and a test of the difference between subgroups where the design allows an interaction. Undeclared subgroups are exploratory.

Segments of the exploratory analysis as subgroups: allowed when every variable of the segmentation space is measured before treatment. The pack already separates blocks; a new flag `measured: before | after` on dictionary entries lets the engine check this. If the space holds a variable measured after entry (the thesis pack's spaces do), subgroup effects by segment are refused with that reason, because conditioning on a consequence of the policy biases the comparison. Comparison units are assigned to segments by the fitted model when they carry every variable of the space; otherwise the cell-based rule of M7-11 stays.

### 9.10 Development-only references

As the thesis scripts today: never imported by the product, never in the image, used only by tests marked `oracle_impact`.

| Reference | Licence | Checks |
|---|---|---|
| `rdrobust`, `rddensity` | GPL-3.0-only | point estimate, bandwidth and robust interval of 9.6; density test |
| `differences` or `csdid` | GPL-3.0 / MIT | group-time effects against 9.5 |
| `wildboottest` | MIT | the wild cluster bootstrap of 9.1, if it is written in the engine (Q6) |
| `statsmodels` `TreatmentEffect.aipw` | BSD | the doubly robust code of 9.3, on the population effect |

GPL packages must not enter `requirements.lock`, which a developer installs and `tools/check_licences.py` checks. They go in a separate `requirements-oracle.lock`, installed only by a CI job `oracle-impact` and by a developer who chooses to. Running a GPL tool to compare numbers does not make PoliSight a derived work; nothing of it is copied or distributed. This is my reading, not legal advice: Q5 asks the author to confirm.

### 9.11 Reviewer checklist for an impact finding

Before accepting, the reviewer answers each item (yes, no, not applicable, with a comment); the answers are stored with the review and printed in the methods annex:

1. Is the estimand the one the question asks for?
2. Is the assignment described in the intake what actually happened?
3. For each assumption: is there a reason, outside the data, to doubt it?
4. Do the diagnostics pass, and is what they cannot show understood?
5. Is the estimate larger than the minimum detectable effect, or is the result "no effect detected" with the size that could have been detected?
6. Were there deviations from the plan?
7. Is the wording of the statement faithful to the interval?

A "no" does not block acceptance by itself; it is recorded and shown. `accepted with amendment` lets the reviewer narrow the reading (population, period), never change a figure.

### 9.12 Libraries: summary and fallbacks

| Need | Library | Licence | If a milestone check fails |
|---|---|---|---|
| OLS, logistic, robust errors, power, multiple testing, SARIMAX, `TreatmentEffect` | statsmodels | BSD-3-Clause | none needed: core and stable |
| Fixed effects, clustered errors, event study, `did2s`, saturated event study, randomisation test | pyfixest | MIT | fixed effects through statsmodels with indicator variables; own group-time estimator (9.5) |
| Wild cluster bootstrap | proposed: own implementation, about eighty lines, tested against wildboottest (MIT) in the oracle job, which keeps numba out of the image (Q6) | | wildboottest as a run-time dependency |
| Synthetic control | pysyncon | MIT | own constrained least squares with scipy, pysyncon as reference |
| PDF text | pypdf | BSD-3-Clause | none |

They are grouped in an optional extra `impact` (and `library` for pypdf), installed in the container image. pyfixest brings matplotlib, seaborn and several small packages into the run-time image; Q6 asks whether that weight is acceptable. Every added package goes through `tools/check_licences.py` and into `docs/DEPENDENCIES.md`.

---

## 10. Simulation and value for money

### 10.1 Rule language

A rule is data, never code:

```yaml
rule:
  all:
    - {var: household_income, op: "<=", value: 12000}
    - any:
        - {var: children, op: ">=", value: 1}
        - {var: age, op: between, value: [18, 25]}
amount:                                   # optional: what an eligible unit receives
  kind: fixed | rate | bracket
  value: 30000                            # fixed
  # rate: {of: tuition, share: 0.5, cap: 40000}
  # bracket: {of: household_income, steps: [{up_to: 6000, value: 40000}, {up_to: 12000, value: 20000}]}
```

Operators: `==`, `!=`, `<`, `<=`, `>`, `>=`, `in`, `between`, `is_missing`. Combinators: `all`, `any`, `not`. Evaluated by a small interpreter over recorded variables; no expression is evaluated as code.

### 10.2 What-if simulation (`simulation.rule_change`)

- Inputs: unit records; the current rule (from `policy.applies_to.eligibility.rule`) and one or more alternative rules declared in the plan; optionally a take-up rate by group, entered as an assumption or observed under the current rule.
- Outputs, all aggregates under the minimum cell: units eligible under each rule; who enters, who leaves, who stays; cost under each rule from `amount` (and take-up); composition of entrants and leavers on the equity dimensions and, when available, by segment; the difference in cost.
- Check of the current rule against recorded participation: the share of recorded participants that the declared current rule finds eligible. A low share means the rule or the data are not what was declared; reported as a data-quality finding, without naming units.
- Coverage: the method states the population the data cover. When the data hold current beneficiaries only, "who enters" is "not answerable: needs a population wider than current beneficiaries (applicants, a register of the eligible population, a survey)", and only leavers and savings are reported.
- Static: every statement contains "static simulation: no change in behaviour is modelled (take-up, sorting around the threshold, prices)". With a survey, weights are applied and sampling error is reported by replicate weights when declared, else by a design-based approximation with clusters and strata.
- No unit is listed as gaining or losing. The simulation writes counts and distributions only; unit-level results stay in memory.

### 10.3 Costs

Costs by year from `policy.costs`, each with a source. `economics/costs.py`: conversion to the price year by a deflator series declared in the pack (public aggregate, with its publication), discounting to a base year at a declared rate, perspective (`public_budget` or `society`) deciding which items count. No default discount rate is built in: the pack states it, with its source (Q10).

### 10.4 Cost-effectiveness (`economics.cost_effectiveness`)

- Effect: a validated impact finding for the outcome (its estimate and standard error, or its stored resampling draws), or an entered assumption with a distribution and a source. A finding that is candidate, rejected or not credible cannot be used; the method refuses and says which review is missing.
- Total effect: the effect per unit times the units reached per year, over the horizon; persistence after the observed period is an assumption, entered explicitly (default: none beyond the observed period).
- Uncertainty: 10,000 seeded draws of effect and of each uncertain cost item (fixed, uniform, triangular, normal, as declared).
- Outputs: discounted cost; total effect; cost per unit of outcome with a 95 % range when the effect's interval excludes zero; when it includes zero, the ratio is not printed and the statement says so; the share of draws in which the cost per unit is under a declared threshold; the break-even effect (the effect at which the cost per unit equals the threshold).
- Labelling: when the effect is an assumption, the finding is `cost_result` with `basis: assumption`, the report prints it under "Scenario, not a finding of this evaluation", and no recommendation may cite it as evidence of value for money.

### 10.5 Cost-benefit (`economics.cost_benefit`)

Adds a monetary value per unit of each outcome, each a declared assumption with its source. Outputs: net present value, benefit-cost ratio, the share of draws with a positive net present value, the break-even effect size and the break-even monetary value. Benefits not valued are listed, never set to zero silently.

---

## 11. Evidence library and qualitative analysis

### 11.1 Documents

- Formats: PDF with a text layer (pypdf), Word (python-docx, already a dependency), HTML (standard library parser), plain text. A PDF page without a text layer is counted and reported as unread; no OCR.
- Storage: `library/` of the study: the original file (hash, title, type, date, language), the extracted text, the passages. Readable by analysts and reviewers. Documents are policy texts loaded by the evaluator; the interface says, at upload, that documents holding personal data do not belong here.
- Passages: split on structure first (headings, articles, numbered paragraphs), then windows of about 250 words with an overlap; each passage has an identifier (`D-0003#p12`), its page or section, and its character span in the extracted text.
- Index: embeddings requested from the local model server (`/v1/embeddings`) through `llm.client` and the egress guard, stored as a float32 matrix beside the passages; search is exact cosine similarity (no vector database: corpora of this kind are thousands of passages). A lexical index (TF-IDF, scikit-learn) is always built; retrieval merges both rankings. Without an embedding model the library works on the lexical index alone and says so.
- The embedding model's name and dimension are recorded; changing it re-indexes. `polisight llm doctor` reports whether the server offers embeddings. The stub server gains a deterministic embeddings endpoint (hashed bag of words) so that tests and the no-egress check cover the path.

### 11.2 Answers with citations (`library.documents`)

- Task `document_qa`: the model receives the question and the top passages, delimited and numbered, with the instruction to answer only from them.
- Output schema: `{"found": true | false, "claims": [{"text": "...", "cites": ["D-0003#p12"], "quotes": ["exact words"]}]}`.
- Guardrails, deterministic: every cited passage exists and was among those supplied; every quote is found in its cited passage after normalising spaces and case; every figure in a claim appears in a cited passage; a claim without a citation is dropped. If nothing survives, or `found` is false, or the best retrieval score is under a threshold, the answer is the fixed sentence "Not found in the documents", followed by the nearest passages for the reader to judge.
- A document is untrusted input. Its text reaches the model as delimited data; the model has no tool and can trigger no action; whatever it writes passes the schema and the checks above. A test plants an instruction inside a document and checks that the answer still only quotes passages.
- An answer accepted by a reviewer becomes a `document_evidence` finding: the claim, the quotes, the passages. It can support the relevance and coherence questions, and the source of a cost item or of an intake field.

### 11.3 Qualitative material (`qualitative.themes`)

- Corpus: contributions (an answer to an open question, an interview, a submission), each with optional `respondent_group`. Contact details are stripped at ingestion with the existing text rules, plus a list of names when the study declares one. Stripping does not make free text anonymous: the material stays in zone A, and only codes and counts leave it.
- Codebook: codes with a definition, inclusion and exclusion notes and examples. The model may propose a draft from a seeded sample (`codebook_proposal`); a human edits and approves; the approved version has a hash. Coding refuses to run on an unapproved codebook.
- Coding (`qual_coding`): for each contribution the local model returns zero or more codes from the closed list (schema enum), at temperature 0 with the run seed. An unknown code is a schema failure, repaired once, then the contribution is counted as "not coded".
- Human sample: an analyst codes a seeded random sample (default 100 contributions, at least 50) without seeing the model's codes. Agreement: Cohen's kappa per code and prevalence (`sklearn.metrics.cohen_kappa_score`). A theme whose kappa is under 0.60 is `not_credible` (convention, Q11); with a sample under 50 the theme stays a candidate with "agreement not assessed".
- Findings (`qualitative_theme`): number and share of contributions per code, overall and by respondent group, under the minimum cell rule; co-occurrence of codes where cells allow.
- Quotations: an analyst can read the contributions under a code (zone A, logged). No quotation enters a finding, an export, a report or an evidence pack. Q12 asks whether reviewers should see them too.
- Arabic and other languages: coding quality depends on the model. The agreement sample is the safeguard and is computed per language when the corpus declares one.

---

## 12. Rule changes: exact text

Made in the pull request of milestone 10, which introduces impact findings; not before.

### 12.1 `CLAUDE.md`

Replace, under "Product":

> - Never label a unit as fraudulent or as a failure. Segments are not administrative categories. No output is presented as a causal effect.
> - The counterfactual-readiness module is the only place that speaks of effects. It stays in `polisight.counterfactual`, writes to `<run>/counterfactual/` only, and its outputs never enter findings, exports, reports or LLM inputs.
> - The LLM receives validated aggregate findings only, and its text is a draft until a reviewer accepts it.

with:

> - Never label, score or rank a unit, and never call one fraudulent or a failure. Segments are not administrative categories.
> - An effect is reported only as an impact finding: produced by a registered impact design, stating its estimand, design, assumptions, diagnostics and uncertainty, and accepted by a reviewer. A descriptive finding is never worded causally.
> - A result that fails its diagnostics is kept and shown as not credible. It is never hidden and it cannot support a recommendation or a cost analysis.
> - Impact, simulation and cost methods run only under a locked analysis plan. Anything outside the plan is recorded as a deviation or labelled exploratory.
> - Feasibility of a design is decided by the advisor's decision table, never by the language model.
> - The LLM receives validated aggregate findings, policy documents loaded into the evidence library, and declared qualitative material after contact details are stripped. It never receives administrative rows. Its text is a draft until a reviewer accepts it.
> - Generated text may use causal wording only in a claim that cites a validated impact finding and names its design and its interval.

Under "Checks", the sentence on `pytest -m counterfactual` is replaced by the checks of section 15, each added in the milestone that introduces it. The data rules, the process rules and every other product rule are unchanged.

### 12.2 `docs/SPEC.md` section 2

Replace the first paragraph and the first non-goal:

> PoliSight is an on-premise product that takes the administrative records of a support programme and produces: a documented, privacy-preserving preparation; the structure of the beneficiary population; findings that passed four validation filters; and text drafted by a local LLM from those findings.
>
> - PoliSight does not estimate causal impact. The counterfactual-readiness module (milestone 7) is separate and its outputs never appear among findings.

with:

> PoliSight is an on-premise toolbox for evaluating a public policy before, during and after implementation. From a declared policy and declared data it says which evaluation questions can be answered and with which design; it produces descriptive findings, impact findings, simulations and cost results that passed four validation filters; it draws on documents and qualitative material; and a local LLM drafts text from validated results. Phase 1 is specified in this document, phase 2 in `docs/SPEC_PHASE2.md`.
>
> - PoliSight reports an effect only as an impact finding (`docs/SPEC_PHASE2.md`, section 5): a registered design, a stated estimand, assumptions, diagnostics and uncertainty, and a reviewer's acceptance. It presents no other output as a causal effect, and it does not choose a design that the advisor's table finds not feasible.

The other four non-goals stay word for word. Section 20 (milestone 7) gains a closing note that M7-1, M7-2 and M7-13 are superseded by milestone 10, with a pointer here.

---

## 13. Language layer

### 13.1 Inputs

| Input | Since | Content | Never |
|---|---|---|---|
| Evidence pack of findings | phase 1 | validated findings (all families from milestone 10), limits, numeric index | rows, unit identifiers, free-text values |
| Column summaries (`column_roles`) | 14 | headers, types, distinct counts, most frequent values at or above the minimum cell | rows; values of columns flagged as identifiers or free text |
| Pasted policy text (`intake_extraction`) | 9 | what the evaluator pastes | |
| Passages (`document_qa`) | 13 | passages of documents in the library | |
| Contributions (`codebook_proposal`, `qual_coding`) | 13 | declared qualitative material after stripping | administrative rows; the link between a contribution and a unit |

All through the same client and egress guard, to a server inside the network. The no-egress test covers every task and the embeddings path.

### 13.2 Causal wording, claim by claim

Evidence pack schema version 2: `rules.causal_wording` becomes `"impact_findings_only"`, and each finding in the pack carries `family`, `status` and, for impact findings, `design.label`, the estimate and the interval references.

For each claim of a generated text, the linter of phase 1 runs first. If it reports causal wording, the claim is accepted only when all of these hold; otherwise it is a violation, handled as today (one repair, then the deterministic fallback):

1. the claim cites at least one finding with `family: impact` and `status: validated`;
2. the claim's text contains that finding's design label, or a synonym registered with the method, in the language of the text;
3. the claim's figures include both bounds of the finding's interval (for a synthetic control: the permutation p-value and the leave-one-out range), verified against the numeric index as every figure is;
4. the direction stated agrees with the sign of the estimate;
5. when the interval includes zero, the claim does not state an effect and does not state "no effect": the accepted form is "no effect was detected; an effect of at least [minimum detectable effect] would likely have been detected";
6. the population and period of the estimand are not widened: a claim that names a population or period must use the finding's own.

Items 2 and 6 are string checks against values carried by the finding; they are conservative, and a correct sentence phrased freely can be refused. That is the intended side to err on.

A claim citing only descriptive, simulation, cost-by-assumption, document or qualitative findings keeps the phase 1 rule: no causal wording. Simulation results have their own required phrase (static, no behavioural response).

Recommendations: `rests_on` may name validated findings of any family, but a recommendation whose text is causal must rest on an impact finding, and none may rest on a `not_credible` or exploratory result.

### 13.3 Harness

The evaluation harness gains gold points for the new tasks on the synthetic packs (intake extraction from a synthetic decree, document answers including questions whose answer is absent, coding agreement). One more command for the author to run on real Gemma is added to "Waiting for the author" when milestone 13 ends.

---

## 14. Interface

### 14.1 Creating a study in the browser

A guided sequence; each step saves a draft, and the result is a version 2 pack written to the instance's pack directory, with its hash, that the command line can run as well.

1. Policy: the intake form of section 3.2. A text can be pasted; proposed values appear beside each field with the supporting span, to confirm or discard.
2. Data: upload of source files to the study's directory under the data root (size limit, type check, hash, audit entry; files are stored as uploaded and read with the existing whitelist). Each file is declared as a dataset shape.
3. Columns: for each source, map columns to names, types, roles and identifier status. Suggestions come from deterministic rules first (types, uniqueness, date patterns) and from the local model when configured; nothing is applied without the analyst's click. Direct identifiers must be flagged before any preview; previews show column summaries, not rows.
4. Preparation: cleaning and derivation steps chosen from the closed vocabulary, linkage between sources, the review queue (as today: analysts only, from the vault, logged).
5. Evaluation: theory of change, questions, indicators.
6. Check: the pack validates; the journal of a dry run shows counts.

Uploading changes one statement of phase 1 (sources were read from a directory prepared by an administrator). Uploaded files are raw data with identifiers: they are written under the data root with restrictive permissions, never under the web root, are listed for administrators with their size and age, and can be deleted after preparation since the vault and the study table hold what later steps need. Q13.

### 14.2 Views

| View | Roles | Content |
|---|---|---|
| Policy | analyst, reviewer; decision-maker read-only after sign-off | intake, theory of change diagram |
| Advisor | analyst, reviewer | by question: designs, verdicts, conditions, missing data, minimum detectable effect; the list of unanswerable questions |
| Plan | analyst edits, reviewer reads | entries, lock (hash, time, author), amendments, deviations |
| Evaluation matrix | all study roles (decision-maker: validated rows) | question, indicator, data, method, verdict, findings |
| Impact, one per design | analyst, reviewer | estimand; estimate with interval; the design's plot (event study, discontinuity, synthetic and observed series, segmented series); diagnostics with pass or fail; assumptions; sensitivity; reference estimates, visibly secondary |
| Impact review | reviewer | the checklist of 9.11, accept, amend, reject |
| Simulator | analyst | rule editor, entrants and leavers, cost, incidence |
| Value for money | analyst, reviewer | costs by year, ratio or net value with its range, break-even |
| Library | analyst, reviewer | documents, search, question and cited answer, passages |
| Qualitative | analyst (quotations), reviewer (themes) | codebook, agreement, themes |
| Findings and review | as today | all families, filter by question and criterion; not-credible results shown with their failed diagnostic |
| Decision-maker | decision-maker | by evaluation question: validated findings, impact findings with design and interval, accepted texts, unanswerable questions |
| Recommendations | all study roles | owner, due date, status history |

Charts stay own SVG, in English and French, with no asset from another host. An interval is always drawn with its estimate. A not-credible estimate is drawn hatched and labelled.

### 14.3 Reports by evaluation question

Structure, same deterministic builder, HTML, Word and PDF, English and French:

1. Summary: one paragraph per question, from validated findings only.
2. The policy and its theory of change.
3. Evaluation matrix.
4. For each criterion, each question: what was asked; data and design, with the advisor's verdict; findings (impact findings with estimand, design, interval, diagnostics in brief); what cannot be concluded; not-credible results, named as such.
5. Questions that could not be answered, and the data that would allow it.
6. Who the policy reaches (the phase 1 report, as a chapter).
7. Value for money. Scenarios based on assumptions under their own heading.
8. Deviations from the analysis plan.
9. Limits.
10. Methods annex: per method, assumptions, diagnostics and thresholds, inference, library versions, plan hash and lock time, reviewer checklist answers.

A study with no question (a version 1 pack) produces the phase 1 report unchanged.

### 14.4 Recommendation tracking

A recommendation accepted by a reviewer can be given an owner (free text: a role or a service, not necessarily a user), a due date and a status (`proposed`, `accepted`, `in progress`, `done`, `dropped`), each change recorded with author, time and note, append-only. A list by status and due date; an export. No reminder is sent anywhere (no e-mail, no outbound call).

---

## 15. Verification

### 15.1 What must not move

- `pytest -m oracle`, replication mode, the thesis scripts under `reference/`, and the files they compare are not edited by phase 2. A test added in milestone 8 hashes the oracle test files and `replicate.py` against values recorded at the start of phase 2, so that an accidental edit fails in review.
- Every phase 1 check keeps passing in every milestone: determinism, disclosure, guardrails, no egress, web, browser, generality, packaging, licences. `pytest -m counterfactual` passes until milestone 10, where its tests are rewritten against the new rules in the same pull request that changes `CLAUDE.md`: the assertions about separation are replaced by assertions about impact findings (section 5.1), and the planted-effect test moves to `recovery`.

### 15.2 New checks

| Marker or command | Content | From |
|---|---|---|
| `pytest -m migration` | version 1 packs give identical hashes and artefacts; database migrations from every earlier version | 8 |
| `pytest -m registry` | spec validation; refusals; the wrapped exploratory method gives identical artefacts; the example plug-in is discovered and run | 8 (plug-in: 14) |
| `pytest -m plan` | lock hash; refusal of impact methods without a lock; refusal to read later outcomes before the lock; deviations recorded and printed | 8 |
| `pytest -m advisor` | one test per row of section 8.2, named after the row; unanswerable questions listed; minimum detectable effect against a simulation | 9 |
| `pytest -m recovery` | each estimator on synthetic data with a planted effect: the 95 % interval contains the truth and the estimate is within the tolerance stated for it | 10, 11, 12 |
| `pytest -m coverage` | over 200 seeded datasets per estimator: share of 95 % intervals that contain the truth between 0.91 and 0.99; with no planted effect, share of rejections at 5 % between 0.02 and 0.09. For permutation-based designs: the rejection rate under no effect | 10, 11 |
| `python tools/coverage_study.py --reps 2000` | the same at a size that narrows the bands; prints one table; its output is pasted into `docs/PROGRESS.md` at the end of the milestone | 10, 11 |
| `pytest -m diagnostics` | planted violations are caught: a planted pre-trend fails the pre-trend test; a manipulated running variable fails the density test; a jump in a covariate fails continuity; a poor fit blocks the synthetic control; a concurrent break fails the stability check of the series; unbalanced attrition is flagged | 10, 11 |
| `pytest -m oracle_impact` (CI job `oracle-impact`) | development-only references of section 9.10 | 10 |
| `pytest -m generality` (extended) | the three new packs end to end with no engine change; engine free of their vocabulary | 9 to 12 |
| `pytest -m guardrails` (extended) | causal wording refused on a descriptive finding, accepted on a validated impact finding with design and interval, refused when the finding is candidate or not credible; document answers cite passages that exist; quotes verified; planted instruction in a document ignored | 10, 13 |
| `pytest -m disclosure` (extended) | every new table, plot data, export and evidence pack; aggregate inputs under the three disclosure values | 8 onward |
| `pytest -m no_egress` (extended) | embeddings and every new task against the stub, with outbound connections blocked | 13 |
| `pytest -m economics` | discounting and ratios against hand-computed cases; refusal of unvalidated effects; break-even; scenario labelling | 12 |
| `pytest -m qualitative` | codebook approval gate; closed codes; agreement computed; themes under the minimum cell withheld; no quotation in any export | 13 |

The tolerances of `recovery` are fixed per estimator when it is written and recorded in the milestone's section of this document; they are not adjusted afterwards to make a test pass. If an estimator misses its tolerance or its coverage band, the result is reported and the estimator is fixed or withdrawn.

### 15.3 Synthetic packs with planted truth

| Pack | Policy | Data | Designs it exercises | Planted |
|---|---|---|---|---|
| `clean_air_regulation` | a regulation applied to some districts from a date; no beneficiary list | `place_panel` of published-style statistics, a national `time_series`, a decree as a document | synthetic control, difference in differences on places, interrupted series | an effect on the outcome; a variant with a concurrent event; a variant with poor fit |
| `study_grant_threshold` | a grant for households under an income threshold, partial take-up | `unit_cross_section` of applicants on both sides, outcome after | sharp and fuzzy discontinuity; simulation of a moved threshold; cost-effectiveness | an effect at the cut-off; a variant with manipulation of the score; a variant with a discrete score |
| `school_meals_rollout` | a programme rolled out by district in phases; a first phase drawn by lottery | `unit_panel` of schools by year, clusters, costs; open answers from a consultation | staggered entry, difference in differences, experiment on the lottery phase, qualitative themes, cost-benefit | effects that grow with time since entry and differ by cohort; a variant with a pre-trend |
| `training_jobseekers` (existing) | unchanged files | the waiting list and employment records of milestone 7 | matching and weighting, sensitivity | the planted gain and unrecorded gap of M7-14 |

All names, places and texts are invented; none of this vocabulary may appear in the engine. Each generator writes its truth file, as today.

---

## 16. Milestones and acceptance

Each ends with passing checks, a pull request and an update of `docs/PROGRESS.md`.

| # | Milestone | Delivered | Accepted when |
|---|---|---|---|
| 8 | Foundations | pack version 2 and migration; dataset shapes and roles; disclosure of aggregate inputs; method registry; `structure.exploratory`; finding schema 2 and filters by family; evaluation framework; analysis plan; `clean_air_regulation` pack (data and declaration only) | `migration`, `registry`, `plan` pass; phase 1 checks unchanged; a study without a unit registry prepares and reports "exploratory structure: not applicable" |
| 9 | Design advisor | facts; decision table; minimum detectable effect; unanswerable questions; `polisight advise`; advisor view; intake extraction and explanation tasks; the three new packs declared | one test per row; the three packs and the two old ones receive the expected verdicts; readiness conditions of milestone 7 reproduced by the advisor for the second pack |
| 10 | Impact, unit level | experiment; matching, regression adjustment, weighting, doubly robust, sensitivity; difference in differences with event study; staggered entry; discontinuity; subgroups; impact findings; reviewer checklist and workflow; causal linter by claim; rule changes of section 12; `counterfactual` package dissolved | `recovery`, `coverage`, `diagnostics`, `oracle_impact`, extended `guardrails` pass; coverage table pasted; a validated impact finding reaches the decision-maker view and the report with design and interval; a not-credible one is shown and cannot be cited |
| 11 | Impact, aggregate data | synthetic control; interrupted series; difference in differences on places; few-cluster inference | same markers for these designs; the regulation pack runs end to end |
| 12 | Simulation and value for money | rule language; what-if simulation; costs; cost-effectiveness; cost-benefit | `economics` passes; the simulator recovers the planted entrants and cost; scenarios are labelled; refusal of unvalidated effects |
| 13 | Evidence library and qualitative | documents, index, retrieval, cited answers; codebook, coding, agreement, themes; embeddings in stub and doctor | `qualitative`, extended `guardrails` and `no_egress` pass; "Not found in the documents" returned on absent answers; one command for real Gemma handed to the author |
| 14 | Interface and workflow | study creation in the browser; new views; reports by question; recommendation tracking; `docs/PLUGINS.md` and the example plug-in; guides in both languages | browser test covers creation of a study without YAML and each new view, in English and French; report by question on the three packs; plug-in test |

Designed for, not built (later plug-ins; the interface of section 4 is what makes them possible): monitoring alerts and forecasting, process mining, maps and satellite imagery, network analysis, machine-learning record linkage, effect heterogeneity by machine learning, federated analysis, single sign-on, generation in Arabic, OCR; and, from this specification: bounds on violations of parallel trends, augmented synthetic control, behavioural response in simulations.

---

## 17. Open questions

Each has a proposed default; work proceeds on the defaults unless told otherwise.

| # | Question | Proposed default |
|---|---|---|
| Q1 | The three checks under "Waiting for the author" are still open. Should phase 2 start before the replication table on real data is back? | Yes: phase 2 does not touch replication mode, and section 15.1 guards it. The table is still wanted before a first release |
| Q2 | Impact findings on real data: the rule that real data are processed only by the author stays. Is one command per design, printing estimate, interval and diagnostics as aggregates, the expected way to try them? | Yes, as for `replicate` |
| Q3 | Small territories in a public aggregate: should a minimum population be enforced (section 3.6)? | Not by default; the pack may set `privacy.min_place_population` |
| Q4 | Thresholds of the advisor and of the diagnostics (30 per arm, 10 treated clusters, p = 0.05 for the pre-trend and density tests, 0.25 for standardised differences, 12 points before a break, 8 periods and 5 donors for a synthetic control) are conventions. Are these the ones to ship? | Yes, each overridable in the pack and printed with the verdict |
| Q5 | GPL-3.0 references (`rdrobust`, `rddensity`, `differences`) used only by a separate CI job and never distributed: acceptable? | Yes, in `requirements-oracle.lock`, outside the product and its image. Otherwise the discontinuity code is tested on planted truth and published examples only |
| Q6 | Weight of the image: pyfixest brings matplotlib, seaborn and others; wildboottest brings numba. Accept both, or write the wild bootstrap ourselves and keep numba out? | Accept pyfixest; write the wild cluster bootstrap in the engine (short, tested against wildboottest in the oracle job) and keep numba out of the image. Changed in milestone 10b, with the author's agreement: pyfixest is a CI reference only (M10b-1) |
| Q7 | Should an impact finding need a second reviewer, or a reviewer with a declared method competence? | One reviewer and the checklist of 9.11; a second signature can be required per study (`review.impact_signatures: 2`) |
| Q8 | Attrition thresholds in an experiment (warning above 5 points of difference, not credible above 10) | As stated |
| Q9 | Threshold on the fit of a synthetic control before the start (0.75 on the index of section 9.7) | As stated |
| Q10 | Discount rate and deflator: no default in the engine, the pack states them with a source. Is there a national reference rate you want in the demonstration packs? | Demonstration packs use an invented rate, labelled as such |
| Q11 | Agreement threshold for themes (kappa 0.60) and sample size (100, at least 50) | As stated |
| Q12 | Who may read quotations from qualitative material: analysts only, or reviewers too? | Analysts only, as the brief says; reviewers see themes, counts and the codebook |
| Q13 | Browser upload stores raw files with identifiers on the server (section 14.1). Acceptable with the stated safeguards, or should upload be limited to files without direct identifiers? | Acceptable with safeguards; the administrator can disable upload and keep the data-root directory of phase 1 |
| Q14 | Segments as subgroups are refused when the segmentation space holds variables measured after entry (section 9.9). The thesis pack's spaces do. Agreed? | Yes; a second space built on variables before entry can be declared for that use |
| Q15 | Names of the three synthetic packs and their fictional policies (section 15.3) | As proposed |
| Q16 | Order of preference between feasible designs (section 8.3) | As proposed, overridable in the plan with a recorded reason |
| Q17 | Milestone 10 is the largest by far. Split it in two pull requests (10a: experiment, matching and weighting, review workflow, rule changes; 10b: difference in differences, staggered entry, discontinuity)? | Yes, split |

---

## 18. Decisions taken during milestone 8

Foundations: study model, method registry, findings of phase 2, evaluation framework, analysis plan. No estimator, no new dependency.

| # | Topic | What was done | Why |
|---|---|---|---|
| M8-1 | Migration | A version 1 document is upgraded by `core/migrate.py::upgrade_pack` inside the pack model itself, so every way of building a pack accepts it. The file is never rewritten and its content hash is unchanged. `polisight pack upgrade` writes the version 2 file to another directory, and says that this is another pack content, hence new runs | Section 3.1. Evidence: 142 artefacts of the two shipped packs and of a replication run are byte-identical before and after this milestone, on the same data files and the same commit |
| M8-2 | Optional sections | `population`, `unit`, `sources`, `blocks`, `study_table`, `spaces` have empty defaults. A pack with `population` must still declare all of them; a pack without it must declare at least one dataset and may not declare what needs units (`linkage`, `features`, `spaces`, `corpus`) | A study with no list of beneficiaries is a valid study |
| M8-3 | Which shapes are prepared | All eight shapes and their roles are declared and validated. Preparation is done for place panels and time series. Unit panels, surveys and event logs are refused at preparation with "not available yet": they need pseudonymised identifiers through the vault, and arrive with the milestone that uses them (10). Corpora are located and counted, their files enter the data hash, and their content is not read before milestone 13 | Nothing is half-built: a shape is either checked end to end or refused in words |
| M8-4 | One source per dataset | A dataset other than the registry is built from one declared source (same whitelist and operations as any source). Linkage between sources stays a feature of the registry | Enough for the aggregate shapes; revisited with unit panels |
| M8-5 | Two names differ from the text above | The entity kind is `place`, not `territory`: the second pack has a variable called `territory`, and the engine may not hold a name of a pack. Links of a theory of change use `source` and `target`, not `from` and `to` | The vocabulary test; `from` is a reserved word in Python |
| M8-6 | What is written | `results/datasets/<name>.csv` holds the variables that have a role, and nothing else, sorted by place and period; `summary.json` holds counts (rows, places, periods, missing periods, places with every period, treated places, treatment reversals, rows dropped). Duplicated place and period, unparsable periods and missing keys are errors that give counts, never values | Zone B; whitelist; aggregates only on the command line |
| M8-7 | Aggregate inputs | As section 3.6: a public aggregate cites its publication; a derived aggregate needs `cell_count`, and rows under the minimum cell are dropped at ingestion and journaled; `privacy.min_place_population`, when set, removes smaller places. The number of treated places of a public aggregate is printed as it is: places are not units | Tests under `pytest -m disclosure` |
| M8-8 | Method interface | `MethodSpec`, `Requirement`, `Assumption`, `DiagnosticSpec` as in section 4.1. A method has `spec` and `run`; `feasibility` is added with the advisor (milestone 9), where `Facts` is defined. `applicable(spec, pack)` answers the narrower question "does the pack declare data of the shape and roles needed" | The advisor's table is milestone 9 |
| M8-9 | Registry refusals | Identifier not of the form `family.name`; unknown question type, shape or role; finding kind outside the closed list or of another family; an impact method without estimand, assumption or diagnostic; an impact, simulation or cost method that does not require a locked plan; an assumption that names an undeclared diagnostic; a duplicate identifier (the message names who registered it first) | Section 4.2 |
| M8-10 | Plug-ins | Discovered through the entry-point group `polisight.methods`; the provider's distribution name is recorded in `results/methods.json`. Tested with a stand-in entry point; the installable example and `docs/PLUGINS.md` are milestone 14, as planned | Section 4.2 |
| M8-11 | The exploratory analysis | Registered as `structure.exploratory`. The wrapper calls `analyse` and nothing else; `polisight analyse` still calls the same function directly. A test runs both on copies of one run: every artefact is identical, the wrapped run adds `results/methods.json` only | Section 4.3 |
| M8-12 | Findings | The model gains `family`, `method`, `questions`, `plan`, `impact`, and the status `not_credible`. These fields are written only when set, so a finding of the exploratory analysis has exactly the keys it had; `findings.json` takes `schema_version: 2` only when it holds a finding of a phase 2 family | "Its behaviour does not change" |
| M8-13 | Status rules | For a phase 2 kind: a reviewer's rejection gives `rejected`; otherwise a failed decisive diagnostic, or a failed statistical or robustness filter, gives `not_credible`, whatever the reviewer decided; a failed interpretability filter gives `rejected`. The model itself refuses a validated finding that carries a failed decisive diagnostic. Evidence packs and released lists select by status, so a non-credible result enters neither | Section 5.1 |
| M8-14 | Plan and run identity | Section 6.4 says the plan hash is part of the run identifier. It is not: the run identifier is fixed at preparation, which does not depend on the plan, and changing it later would break the rule that a run is immutable. Instead the locked plan is copied into the run (`evaluation/plan.lock.json`), a run accepts one plan (a different lock is refused: an amended plan needs a new run), and every finding carries the plan hash | Same guarantee (a result is tied to one plan), without rewriting the registry of a run |
| M8-15 | Lock | Canonical JSON (sorted keys, no spaces) of the plan, SHA-256. A lock file is never overwritten; reading it recomputes the hash and refuses an edited plan. An amendment names its parent's hash and a reason. `polisight plan lock` checks the plan against the pack and the registry first: question, method, question type, dataset shape and roles, indicators, primary outcome, parameters | Section 6.4 |
| M8-16 | Outcomes before the lock | `MethodContext.dataset` serves a method only the roles it declared. Asking for outcomes without a lock is refused; `outcomes="before"` gives the periods before the declared start (panels) or drops the outcomes listed in `measured_after` (cross-sections), and is refused when the intake has no start date | Section 6.4; test `test_later_outcomes_are_not_served_before_the_lock` |
| M8-17 | Deviations | A method that needs a plan and is not in the locked one runs only with a stated reason, recorded in `evaluation/deviations.json` (`DV-nnn`, what, why, who, when); its findings carry `plan.status: deviation` and can never be `primary`. The time of a deviation is, with the time of a run and of a lock, outside the determinism guarantee | Section 6.4 |
| M8-18 | Evaluation matrix | Written to `<run>/evaluation/matrix.csv` and `.json`, not yet to `exports/`: it joins the exports with the reports by question (milestone 14). It distinguishes two cases that section 6.3 merged: "cannot be answered with the data declared" (a method exists and the data do not allow it) and "no registered method answers this type of question" (a limit of the tool at this milestone). A pack without questions has no matrix | Honest wording: the second case is not the data's fault |
| M8-19 | Third pack | `clean_air_regulation`: a regulation on places, a place panel and a monthly series declared as public aggregates, a decree as a document corpus, a theory of change, three questions. Its generator plants an effect of -3.0 then -4.5 µg/m³ on regulated places, chosen by a recorded characteristic plus noise | Section 15.3; the designs that use it are milestone 11 |
| M8-20 | Web application | A pack without a unit registry is not offered in the interface, and `polisight demo` offers the two packs that have one: every present view shows the population reached. The command line runs such a study. No database table is added: plans and deviations are files of the run for now, and their tables come with the review workflow of milestone 10 | Section 7 planned a first database step here; nothing in this milestone would use it |
| M8-21 | Errors | A pack file that is not valid YAML gives a one-line error with the line number instead of a traceback | Found while writing the third pack |

Checks added: `pytest -m migration`, `pytest -m registry`, `pytest -m plan` (30 tests in `tests/test_foundations.py`, including the hash guard on the oracle files and on the replication package). `pytest -m disclosure` and `pytest -m determinism` each gain tests on the registry-less study.

Not delivered in milestone 8, with the milestone that takes each: preparation of unit panels, surveys and event logs (10); reading of corpora (13); `feasibility` and the advisor's verdict column of the matrix (9); the matrix among the exports and reports by question (14); database tables and views for plans (10, 14); the installable example plug-in (14).

---

## 19. Decisions taken during milestone 9

The design advisor. No dependency added.

| # | Topic | What was done | Why |
|---|---|---|---|
| M9-1 | Where the table lives | `advisor/table.py` holds every design with its rows, as data: identifier, condition on `Facts`, verdict, reason and remedy in English and French. It does not wait for the estimators: a design is judged whether or not its method is registered, and the output says "method not yet available" where it is not. Methods of milestones 10 to 13 register under the same identifiers | Section 8 asks for the table now; the estimators come later |
| M9-2 | Number of rows | 65, not the 50 of section 8.2 as written. Each of the six "other methods" (X1 to X6) became one row per verdict (X1n, X1; X2n, X2c, X2; and so on), so that every verdict has its own identifier and its own test; cost-benefit adds X4n; the interrupted series has I2p for a place panel read as a series. One test per row, named after it; a test fails if a row has no case | "A test for each row" is only checkable if a row is one verdict |
| M9-3 | How rows combine | For one design: every row that matches is collected; the most severe verdict wins (not feasible, then on conditions, then feasible) and its first row decides; the other matching rows are listed as conditions. When the design is not feasible only the blocking rows are listed. The "always on condition" rows apply unless a row blocks; the plain "feasible" rows apply only when nothing else matched | Section 8.2 said "first match, later matches add their condition", which let a later blocking row be reported as a condition |
| M9-4 | Facts | One `Facts` per dataset: the intake plus counts read from the prepared files (units by arm, clusters, periods before and after, entry dates, never-treated units, reversals, units and distinct score values on each side of a cut-off within one standard deviation, treated and donor places, points of a series, seasonal cycles). Counting reads identifiers, periods, treatment columns and whether an outcome is recorded, never the value of an outcome after the start. An undeclared assignment is read as unknown: every design that needs to know it is not feasible | Section 8.1; "undeclared is never a guess" |
| M9-5 | Which dataset a design is judged on | Each design names the shapes it reads; it is judged on every dataset of those shapes and the best verdict is kept with the dataset's name | A pack can hold several datasets |
| M9-6 | Comparison pool of a version 1 pack | For a registry with a `counterfactual:` section the command line and the job runner call the readiness assessment of milestone 7 and hand its result to the advisor (the advisor itself does not import that module, which stays apart until milestone 10); the advisor takes from it whether the pool, the outcome after and the outcome before exist. The six readiness conditions are printed with the advice, identical to the module's own. The pool is still read in memory and never stored; without the data directory nothing is assumed about it | Acceptance: "readiness conditions of milestone 7 reproduced" |
| M9-7 | Thresholds | `advisor/thresholds.py`, the defaults of section 17 Q4, overridable under `advisor.thresholds` in the pack, written in `advice.json` and described there as conventions | Section 8.1 |
| M9-8 | Minimum detectable effect | Two groups, with a design effect from the intra-cluster correlation of outcomes before the start and the mean cluster size; for panels, on the change of the outcome between earlier periods; for a discontinuity, on the units within one standard deviation of the cut-off with the boundary factor 4.8 of a triangular kernel, divided by the jump in the share treated when the design is fuzzy. For a synthetic control and an interrupted series the figure needs the design itself (placebo effects) and is announced as such: milestone 11. Every figure names where its variance comes from and says it is an approximation. `statsmodels` is not a dependency yet, so the normal quantiles come from scipy | Section 8.4. A simulation test checks the stated power (0.77 to 0.83 over 4,000 draws) |
| M9-9 | Preference between feasible designs | By rank: experiment, discontinuity, staggered entry, difference in differences, synthetic control, interrupted series with a comparison series, matching and weighting, interrupted series alone. Staggered entry and difference in differences with a random order are not ranked apart from the others of their kind: the lottery is stated as a condition (G6) instead | Simpler than section 8.3 and loses nothing: both designs cannot be feasible on the same dataset |
| M9-10 | Output | `<run>/evaluation/advice.json`: thresholds, facts by dataset, readiness, every design with verdict, deciding row, reason, remedy, conditions, minimum detectable effect and whether its method is registered; by question, the feasible designs in order of preference, or why none is; the list of questions that cannot be answered. The evaluation matrix gains `designs_feasible` and a status "a design is feasible; its method is not available in this version" | Section 8.3 |
| M9-11 | Unit panels | Brought forward from milestone 10, because the advisor needs their counts. Unit identifiers are replaced by pseudonyms seeded by the vault, the correspondence is written encrypted to the vault, and the table goes to `store/datasets/` (zone A), never to `results/`. A unit panel without a vault directory is refused. Surveys and event logs are still declared only | M8-3 |
| M9-12 | Two packs | `study_grant_threshold`: applicants on both sides of an income threshold form the unit registry; take-up is partial (planted 0.85 below, 0.03 above); effects planted on enrolment (+0.12) and credits (+4). It has a unit registry, so the existing analysis, reports and interface run on it. `school_meals_rollout`: schools by year, districts entering in 2019, 2021 and 2023 in an order that follows attendance plus noise, some never; effects that grow with the years since entry and differ by wave; a consultation as a qualitative corpus | Section 15.3 |
| M9-13 | Language tasks | `llm/assist.py`. Intake extraction: a proposal is kept only when its field is in the closed list, its value has the right form and its span is found in the pasted text; nothing is saved. Explanation: every paragraph cites rows that the advice holds and states the verdict the table gave for them, in the wording of the interface; otherwise the whole answer is replaced by the text of the table. Both go through the same client and egress guard; the stub answers both. They are separate from the evidence-pack pipeline, because their input is not findings | Section 8.5: the model decides nothing |
| M9-14 | Interface | A tab "Design advisor" for analysts and reviewers (verdict, reason, conditions, what would change it, smallest detectable effect; questions when the pack declares some), written at the end of a run by the job. The route serves the advice without the counts behind it. Decision-makers and administrators do not see it | Section 14.2. The intake form and the confirmation of proposals in the browser are milestone 14 |

Checks added: `pytest -m advisor` (81 tests in `tests/test_advisor.py`: 65 rows, the combination rules, thresholds, the minimum detectable effect, the five packs, unit-panel pseudonymisation, the two language tasks, the matrix), one API test, and the browser test opens the new tab.

Not delivered in milestone 9: the minimum detectable effect of a synthetic control and of an interrupted series (11); `feasibility` contributed by a plug-in method (the table is built in; the hook comes with the first registered impact method, 10); the intake form in the browser (14).

---

## 20. Decisions taken during milestone 10a

First half of milestone 10 (question Q17): randomised experiment, matching and weighting, the review of effects, the rule changes of section 12. One new dependency: `statsmodels`.

| # | Topic | What was done | Why |
|---|---|---|---|
| M10-1 | Estimators of the effect on participants | Regression, weighting and doubly robust estimates are solved as one system of estimating equations in `impact/weighting.py`, with the two models fitted by statsmodels. Section 9.3 planned to call `TreatmentEffect` for the first two; it is the reference of a test instead (equal estimates, standard errors within 0.0001) | One sample, one set of standard errors, and clustering for all three |
| M10-2 | Randomisation test | Exact redraws within strata, statistic linear in the outcome, interval by inversion. Used when fewer than 30 clusters or 10 treated ones were randomised, and as a check of the analytic p-value otherwise. Size measured on 4,000 simulated experiments with 12 clusters: 4.4 to 5.0 %. The wild cluster bootstrap of section 9.1 comes with difference in differences (10b): in an experiment the assignment is known, so redrawing it needs no approximation | Section 9.1, Q6 |
| M10-3 | Units without a counterpart | A category held by fewer than the minimum cell of units in either group is outside common support, and so are its units. Found when one participant of a year absent from the pool stopped the whole estimate | They are counted in the share with comparable units, not ignored |
| M10-4 | The outcome before entry | A standardised difference above 0.25 that remains on it is decisive, 0.10 a notice: the thresholds of any other characteristic. A first version had a notice only, and the second pack then gave 1.77 months, with an interval that excludes the planted 1.33, as a credible candidate. The threshold is the one section 9.3 states for balance; it was not fitted | Section 9.3 lists the earlier outcome with balance |
| M10-5 | What no diagnostic sees | On the second pack over 40 datasets (planted 1.33): 1.76 without the earlier outcome, never covering; 1.49 with it as a covariate, covering in 25 % of the datasets, and no diagnostic fails. The generator plants a gap that no file records. This is the limit of the design, not of the code; the sensitivity analysis and the reviewer's third question are what remains against it | Reported, not tuned |
| M10-6 | Agreement between estimators | The model-based estimates must lie within the primary interval (decisive); exact matching in cells is a notice, because its cells are coarse | Section 5.3 |
| M10-7 | Subgroups | Declared in the plan, at most ten levels, corrected with the secondary outcomes (Holm by default); a test of the difference between independent subgroups. Segments are allowed only when every variable of the space is declared `measured: before` in the dictionary (new field); without the declaration they are refused. With a comparison pool each segment is compared with the whole pool, and no test between segments is given | Section 9.9, Q14 |
| M10-8 | "Detected" | An effect is announced only when its interval excludes zero and its corrected p-value, if any, is under the level. Otherwise the statement says that no effect was detected, with the size that would likely have been | An interval that excludes zero before correction is not a detection |
| M10-9 | Diagnostics as findings | Diagnostics live inside the impact finding, with label, value, threshold and verdict, and as statistics. No separate `design_diagnostic` findings are produced; the kind stays available to plug-ins | A reviewer would otherwise review each diagnostic apart from the estimate it belongs to |
| M10-10 | Feasibility | An impact method asks the advisor's table before it runs and refuses a design judged not feasible, with the row | Section 12.2 |
| M10-11 | Plan proposed by the pack | `designs` holds entries in the form of plan entries. `polisight plan draft` writes them as a file to edit; the web application locks them as they are. One pass per planned question | The plan editor is milestone 14 |
| M10-12 | Review | The seven questions are required to accept or amend an effect, stored with the decision, printed in the report. `review.impact_signatures` (1 to 3) asks for several distinct reviewers; one rejection rejects. New results reopen a signed review. Effects are not renamed. No database table: reviews stay files of the run | Section 9.11, Q7 |
| M10-13 | Causal wording | `llm/effects.py` implements section 13.2. The bounds may be given in the text or as cited statistics. An effect that is not validated is not sent to the model at all, even when the caller asks for candidates. Evidence without effects keeps schema 1 and the prompt of phase 1; with effects, schema 2 and a second system prompt | A draft written before review would otherwise have to be refused sentence by sentence |
| M10-14 | Recommendations | An effect that is a deviation or exploratory cannot be the basis of a recommendation, like one that is not credible | Sections 6.4 and 13.2 |
| M10-15 | Second pack | `training_jobseekers` moves to schema version 2 to declare its question and outcome; its data files, analysis and findings are unchanged. Version 1 loading is still tested on the first pack and on the second one as phase 1 shipped it | A plan needs a declared question |
| M10-16 | Sixth pack | `reminder_letter_trial`: assignment by lot within offices, 90 % delivered, planted effects of 10 points and -4 days for a delivered letter. Section 15.3 meant the experiment to use a lottery phase of the school pack; milestone 9 built that pack without one | The shipped example of an effect that can be validated |
| M10-17 | The readiness module | Stays separate and unchanged until 10b, which moves its difference in differences; a transitional line in `CLAUDE.md` says so. Its cell matching moved to `impact/cells.py`, and reading the pool to `prep/comparison.py`, used by both | Removing it now would remove difference in differences from the product |
| M10-18 | Versions recorded | The run registry records the version of statsmodels: one more line in the software table of every report. On the same data, the 87 artefacts of the first pack and of its replication run are otherwise identical to phase 1 | Reproducibility |

Coverage study (`python tools/coverage_study.py --reps 2000`, planted effect 0.5):

| Estimator | Mean error | Coverage of 95 % intervals | False positives at 5 % |
|---|---|---|---|
| experiment (HC2) | 0.000 | 0.947 | 0.049 |
| experiment (40 clusters) | 0.003 | 0.947 | 0.056 |
| randomisation test (12 clusters) | 0.004 | 0.953 | 0.048 |
| selection, regression | -0.002 | 0.947 | 0.057 |
| selection, weighting | 0.001 | 0.942 | 0.071 |
| selection, doubly robust | -0.002 | 0.949 | 0.057 |
| selection, exact cells | -0.001 | 0.956 | 0.029 |
| selection, 60 clusters, doubly robust | -0.003 | 0.927 | 0.060 |

Weighting alone rejects slightly too often, and 60 clusters under-cover slightly; exact cells are conservative. All are inside the bands of section 15.2 except the lower bound for false positives in small runs, which the test sets at 0.01 instead of 0.02 because of the exact cells.

Not delivered in 10a: difference in differences, staggered entry, regression discontinuity, wild cluster bootstrap, the separate CI job for GPL references, preparation of surveys and event logs (10b); editing a plan in the browser (14).

---

## 21. Decisions taken during milestone 10b

Second half of milestone 10 (question Q17): difference in differences with event study, staggered entry, regression discontinuity, the end of the separate readiness module, and the CI job for GPL references. No new run-time dependency.

| # | Topic | What was done | Why |
|---|---|---|---|
| M10b-1 | pyfixest: **departs from the approved default of Q6** | Not added to the run-time dependencies. Fixed effects, the two-stage estimator, the cohort-by-period estimator and the wild cluster bootstrap are written in `impact/panel.py` with numpy; pyfixest is a reference in the CI job only | At version 0.70.1 it brings about thirty packages into the image, among them IPython, matplotlib, seaborn and a package that drives a headless browser: too much to audit on an on-premise server for four estimators. Confirmed by the author on 22 December 2026. To be looked at again if a study needs many fixed effects at once or very large files |
| M10b-2 | Agreement with the references (`pytest tests/test_oracle_impact.py`, synthetic data) | Two-way fixed effects equal `pyfixest.feols` (value to 1e-8, standard error to 1e-6). Two stages equal `did2s` in value to 1e-5. Cohort by period equals the saturated regression to 1e-4. Wild bootstrap p-values within 0.02 of `wildboottest`. Discontinuities given the same bandwidth equal `rdrobust` to 1e-3, standard errors within 1 %; bandwidth ratio between 0.85 and 1.2, median within 3 % of 1. Density test: same verdicts as `rddensity` on one series with and one without bunching | Section 9.10. `differences` was used once by hand and is not in the job: pyfixest covers the same estimator |
| M10b-3 | Test of trends before entry | The joint Wald test that section 9.4 planned rejected 24 to 54 % of the time under parallel trends with 16 to 30 clusters. Replaced by a test that accounts for the number of clusters | A decisive diagnostic that fails half the time on sound data would discard sound results |
| M10b-4 | Few clusters | Staggered entry: each entry cohort's contribution is corrected for its number of clusters, so standard errors are wider than those of `did2s` by about sqrt(m / (m − 1)) with m clusters in the cohort. Difference in differences: wild cluster bootstrap under 30 clusters or 10 treated ones, and no estimate under 6 clusters or 2 in a group. Staggered entry gives none under 10 clusters | Coverage of the corrected staggered intervals: 94 to 96 % |
| M10b-5 | Staggered cross-check | The cohort-by-period estimator must agree with the two-stage one (decisive). The two-way coefficient is shown "for comparison only". On the school pack it gives 1.417 where 1.699 is planted and the two stages give 1.713 [1.507, 1.919] | Section 9.5 |
| M10b-6 | Two measures without a panel | `impact.did` also takes one measure before and one after entry, with participants and a comparison pool | This is what the readiness module did in phase 1 |
| M10b-7 | Announcement | Periods between announcement and start are left out of both the reference and the effect | Row D8: behaviour may change once a policy is announced |
| M10b-8 | Density test | Half of the usual bandwidth: 3.9 to 4.9 % false alarms on four shapes of score | The full bandwidth rejected smooth but curved densities too often |
| M10b-9 | Score with few distinct values: **departs from section 9.6** | The window is the narrowest one that holds 30 units a side, not the largest balanced one. A wider window is a notice, and a comparison between adjacent values on the same side checks for a slope | When the declared characteristics do not follow the score, the largest balanced window is too wide: 1.2 was estimated where 4 was planted |
| M10b-10 | Regression discontinuity, refusals | No estimate with a score of few values when units are clustered. An error, not an estimate, when the pack declares that everyone complied and the data say otherwise | The window's inference assumes independent units; a wrong declaration changes the estimand |
| M10b-11 | Point and interval | The local linear estimate is shown with the robust interval, which is centred on the bias-corrected value; a note says so | Section 9.6 |
| M10b-12 | Smallest detectable effect of a discontinuity: **corrects milestone 9** | The advisor's figure was about half of what the design achieves. It now counts the units in the expected bandwidth and the cost of estimating at a boundary | An optimistic figure would have made a weak design look sufficient |
| M10b-13 | Two designs for one question | A pack may propose several. Each is corrected for multiple tests separately; the second is read as a robustness check. `training_jobseekers` proposes difference in differences first, then matching | The planted gap that no file records biases matching (M10-5) and not the comparison of changes: 1.25 [1.11, 1.39] for 1.31 planted |
| M10b-14 | End of the readiness module | `polisight.counterfactual`, its tab, its route and its tests are removed. The six conditions, the strata, the pool and the calendar of cohorts are now part of the design advisor (`advisor/readiness.py`), with the same content on the same run. `polisight counterfactual` prints where each part went and exits with code 2 | Question Q17. Its unreviewed estimates are replaced by registered designs |
| M10b-15 | Studies without a register of beneficiaries | Reports, the web application, the job queue and `polisight demo --pack` accept them. Sections on the population appear only with a register | The school and regulation packs have none |
| M10b-16 | Charts | Estimate by period since entry, and binned means around the cut-off, in the reports and in the interface. Bins under the minimum cell are not drawn. In reports a table stands next to each chart | Section 14 |

Coverage study (`python tools/coverage_study.py --reps 2000`, planted effect 0.5), estimators added in 10b:

| Estimator | Mean error | Coverage of 95 % intervals | False positives at 5 % |
|---|---|---|---|
| one entry date, 40 clusters | 0.001 | 0.943 | 0.043 |
| one entry date, 12 clusters, bootstrap | -0.001 | 0.948 | 0.055 |
| staggered entry, two stages | 0.000 | 0.945 | 0.048 |
| staggered entry, cohort by period | 0.005 | 0.949 | 0.058 |
| discontinuity, local linear | -0.001 | 0.954 | 0.058 |
| discontinuity, partial take-up | 0.010 | 0.947 | 0.053 |
| window around the cut-off, partial take-up | 0.006 | 0.952 | 0.051 |

The test in the suite runs 200 datasets per scenario. It now judges each mean error against four times its simulation error; the limit of 10a was 0.05 for every estimator, which is loose for the precise ones and within reach of chance for the window (0.050 at 200 datasets, 0.006 at 2,000).

On the same input files, the 87 artefacts of the first pack and of its replication run are identical to phase 1, apart from the run identifier, the commit and the statsmodels line of M10-18.

Limits to know:

- A passed test of earlier trends does not prove that trends would have stayed parallel; every statement says so.
- A discontinuity speaks for units near the cut-off only (limit `L-effect-local`).
- Subgroups are named by the raw value of the variable (`rural_school: 0`), as in the data.

Not delivered in 10b: difference in differences on place panels (11, with synthetic control); preparation of surveys and event logs, which section 20 announced for 10b (12); editing a plan in the browser (14).

---

## 22. Decisions taken during milestone 11

Designs on aggregate data: synthetic control, interrupted time series, difference in differences and staggered entry on places, inference with few treated places. No new run-time dependency.

| # | Topic | What was done | Why |
|---|---|---|---|
| M11-1 | pysyncon: **departs from section 9.7** | The weights are found in `impact/synthetic.py` with scipy; pysyncon is a reference in the CI job only | Same reasoning as M10b-1: it would bring matplotlib and four other packages into the image. The solution is exact and fast enough to repeat for every place. Confirmed by the author on 22 December 2026. To be looked at again if augmented or penalised synthetic controls are wanted |
| M11-2 | Agreement with pysyncon | On four simulated panels: with every earlier outcome as predictor, the same weights to 0.01 and the same error to 0.1 %. With characteristics, a fit at least as good (within 5 %) | Section 9.10. A first version of the search was worse on one panel (0.144 against 0.114): with few characteristics many weights match equally well, and the earlier outcome now decides between them |
| M11-3 | Interval of a synthetic control: **departs from section 9.7** | The interval holds the constant effects that the placebo test does not reject. The leave-one-out range is stated next to it, in words | Section 9.7 used the leave-one-out range as the interval. That range says how much one place matters, not how uncertain the estimate is, and would have been read as a confidence interval |
| M11-4 | Placebo statistic: **departs from section 9.7** | One treated place: average gap after the start, divided by the place's own error before it. Several: average gap of the set, compared with sets drawn among all places, each handled as the treated ones are: none of its places is a comparison for another. The p-value of the usual ratio of errors is kept as a statistic, and the tests limited to 2, 5 and 20 times the treated error are in the report | The average gap is the estimand, and for one place it found a planted effect more often than the ratio (0.52 against 0.44 with 30 earlier periods). Dividing the gap of a set left the interval open in up to 42 % of simulated studies. Reusing the gaps of single places for the sets, which is faster, gave 6.5 to 7 % of false positives |
| M11-5 | Poor fit | The estimate is kept and shown as not credible, not withheld | `CLAUDE.md`: a result that fails its diagnostics is never hidden. Section 9.7 said "blocked" |
| M11-6 | Several treated places | The fit is judged on their average, which is what is estimated; the share of places poorly fitted on their own is a notice | A place that is noisy on its own does not make the average wrong |
| M11-7 | Several start dates | Row S2d added to the advisor's table: a synthetic control is not feasible, the staggered-entry design is | The estimator assumes one start |
| M11-8 | Errors of a series: **departs from section 9.8** | Second-order autoregressive errors, averaged over the strength of the autocorrelation with the weight that the residual likelihood gives to each. No Newey-West, no choice of ARMA orders | False positives at 5 %, on series of 15 to 120 periods with autocorrelation 0.4 to 0.7: Newey-West 14 to 37 %, this method 3 to 9 % |
| M11-9 | Break at an earlier date | Two questions, level and trend, the smaller p-value doubled. False alarms: 1 to 4 % | Section 9.8 |
| M11-10 | Dependence left over | The Ljung-Box statistic is compared with that of independent errors passed through the same model. A notice | The usual table raised a false alarm in 12 to 27 % of simulated series |
| M11-11 | Seasons | Indicators for quarters and months; two pairs of waves for weeks and days, and days of the week. Left out, with a limit, under two full cycles | Section 9.8 |
| M11-12 | Comparison series | Declared in the plan: a covariate of the series, or `untreated_places` on a panel of places; as a difference or as a regressor. Without one, a limit says so. Every declared event inside the window is a limit, by date and text | Section 9.8 |
| M11-13 | Few treated places or clusters | Under 5 in a group, or under 6 in all, the treated ones are drawn again among all. It also applies to panels of units, where milestone 10b gave no estimate under 6 clusters | With 2 or 3 treated places among 40, the wild bootstrap found a planted effect in 0 to 47 % of studies, the redraw in 67 to 82 %, with 4 to 8 % of false positives. When treated places vary twice as much as the others, false positives rise to 21 %: the note under the interval states this assumption |
| M11-14 | Earlier trends with few treated places: **corrects milestone 10b** | The test draws the treated places again | With 3 treated places among 40, the test of 10b rejected 29 % of sound studies; the new one 2 % |
| M11-15 | Counts | Places and periods are counted as such in findings and reports (`treated_places`, `periods_before`), and are not subject to the minimum cell. Rows of a derived aggregate under the minimum cell are still dropped at preparation | Section 3.6: places are not units |
| M11-16 | Questions and datasets: **corrects milestone 9** | A design answers a question only on the datasets that hold the outcomes of that question | The advisor offered difference in differences on districts for a question whose outcome is the national series |
| M11-17 | Smallest detectable effect | Synthetic control: gaps found at an earlier date. Series: the whole design with the variation seen before the start. A test scrambles every later outcome and checks that the figures do not move | Section 8.4 |
| M11-18 | A check that does not apply: **corrects milestone 10b** | The interface shows "not applicable"; it showed "not satisfied" in red | Found on a screenshot. Reports were right |
| M11-19 | Regulation pack | `clean_air_regulation` proposes the three designs. The national series becomes the outcome of its own question (EQ4), because a plan holds one primary outcome per question | Section 6.4 |

Coverage study (`python tools/coverage_study.py --reps 2000`, planted effect 0.5), estimators added here; the figures of the others are unchanged:

| Estimator | Mean error | Coverage of 95 % intervals | False positives at 5 % |
|---|---|---|---|
| synthetic control, 1 place | -0.005 | 0.973 | 0.027 |
| synthetic control, 5 places | 0.001 | 0.943 | 0.054 |
| 3 treated places, places redrawn | 0.005 | 0.945 | 0.051 |
| interrupted series, 20 years | -0.002 | 0.944 | 0.054 |
| interrupted series, 96 months | -0.007 | 0.948 | 0.044 |

Regulation pack, 40 districts, seed 42 (planted: -4.125 µg/m³ in the regulated districts, -1.03 nationally):

| Design | Estimate | 95 % interval |
|---|---|---|
| difference in differences | -4.279 | -5.02 to -3.744 |
| synthetic control | -4.01 | -4.78 to -3.237 |
| interrupted series, national | -1.199 | -1.941 to -0.455 |

Limits to know:

- An interrupted series cannot separate the policy from anything else that changed at the same date.
- With fewer than 19 untreated places, one treated place can never give an effect that is detected at 5 %: the interval is open, and the statement says so.
- Places count the same whatever their population.
- With characteristics declared, the importance found for each place is kept when sets are drawn; searching again for every set would be too slow.

Not delivered in 11: augmented and penalised synthetic controls (section 9.7 leaves them for later).

---

## 23. Decisions taken during milestone 12

Rules as data, simulation of a rule change, costs, cost-effectiveness, cost-benefit, surveys. No new dependency.

| # | Topic | What was done | Why |
|---|---|---|---|
| M12-1 | Rule language | In `core/rules.py`, because a pack is validated with it. A tree of terms read by a small interpreter; nothing is evaluated as code. A missing value leaves a term undecided, and the rule too when the answer depends on it | A unit is never counted as entitled, or as not entitled, for lack of data. Undecided units are counted: a notice above 5 %, not credible above 20 % |
| M12-2 | Amount | `eligibility.amount` in the intake (`fixed`, `rate`, `bracket`); an alternative may declare its own | Section 10.1 |
| M12-3 | Current rule against participation | Share of recorded participants that the declared rule finds entitled: a notice under 90 %, not credible under 50 % | Section 10.2 asked for a data-quality finding. It is a check of the simulation instead, so that a reader of the result cannot miss it |
| M12-4 | Whom the data cover | Decided by the data: participants only when fewer than the minimum cell of others are recorded. Then nobody can enter, only leavers and savings are given, and the statement says so. The advisor uses the same rule (X2c) | A declaration could be wrong without anyone noticing |
| M12-5 | Take-up | Observed by default (overall, or by group of at least 30 entitled units), assumed with its source, or full. The range of the cost reflects this uncertainty, and the sampling error in a survey | Section 10.2 |
| M12-6 | Small groups | When 1 to 4 units would enter or leave, that number, the total under the new rule and every cost that includes them are withheld. Composition passes the disclosure gate | Any of these figures would give the others |
| M12-7 | Surveys | Prepared with a positive weight, one row per respondent and pseudonyms; totals are weighted, with errors between clusters within strata. Replicate weights are not read | Deferred from milestone 10. No shipped pack has a survey; a test builds one |
| M12-8 | Event logs: **not delivered** | Declared and validated, refused at preparation | No method reads them. They will come with the first one that does |
| M12-9 | Costs | Each item in money of the price year, or of each year with a declared price index; an optional factor says how sure it is. The perspective `public_budget` counts budget items, `society` counts all | Section 10.3 |
| M12-10 | Nothing built in | Discount rate, price index, value, threshold: declared in the pack section `economics`, each with its source, and listed again with every result. Without a rate the method refuses | Q10 |
| M12-11 | Which effect | An impact finding that a reviewer has accepted, named by its method in the plan. Otherwise the method refuses and says what is missing. In the web application it waits, and the analyst runs it after the review | The plan is locked before any finding exists, so it cannot name one |
| M12-12 | A result falls with its effect | When the acceptance of the effect is withdrawn, the cost result is shown as not credible, with the reason | A figure must not outlive what it rests on |
| M12-13 | Draws of the effect | 10,000, with the estimate in the middle and the interval of the finding as 95 % range, each side with its own spread. **Departs from section 10.4**, which mentioned stored resampling draws | One rule for every design. Intervals of a bootstrap, a placebo test or a discontinuity are not symmetric |
| M12-14 | Cost per unit | Given only when the interval of the effect excludes zero in the direction of the objective. A draw with no gain counts as infinitely costly | A plain division gives negative costs per unit, which look cheap |
| M12-15 | Do costs and units describe the same policy? **Added** | The declared budget is compared with what the rule grants to the units reached: a notice above a factor of 1.25, not credible above 2 | On a file of 12,000 applicants set against a budget for 817 grants, the first version announced 6,756 per student, about six times too cheap, without a warning |
| M12-16 | Applied to everyone | Every result states that the effect is applied to all units reached, and on whom it was estimated | An effect read near a threshold is not that of every beneficiary |
| M12-17 | Scenario | With an entered effect, the statement starts with "Scenario, not a finding of this evaluation", the report prints it under its own heading, and no recommendation may rest on it | Section 10.4 |
| M12-18 | Generated text | A claim that cites a simulation says "static simulation"; one that cites a scenario says "scenario". Simulations and cost results reach the model only once accepted | Section 13.2 |
| M12-19 | Commands | `polisight simulate` and `polisight cost` run what the locked plan holds. **Added:** `polisight review` lists the released findings and records a decision with its checklist | Without it, a study run from the command line could not have an effect accepted |
| M12-20 | Advisor: **corrects milestone 9** | A rule is judged usable on a dataset only if the dataset holds its variables. The advisor reads acceptances where reviews are stored | It looked at the declaration only; and it never saw an accepted effect, because it read the file of findings, which reviews do not change |

Checks against figures worked out apart, from the raw synthetic files (`tests/test_economics.py`): counts of entrants and leavers exact; costs to the unit; total cost, outcome, cost per unit, net present value and break-even points of the school pack to 0.1 %; weighted totals and design-based errors of a survey to 0.01 %.

School pack, 300 schools, seed 42 (values and thresholds are invented):

| Result | Figure | Range (95 %) |
|---|---|---|
| cost per point of attendance, per school and year, public budget | 7,525 | 6,766 to 9,038 |
| net present value, society | 1,503,128 | -3,039,026 to 4,622,370 |

Grant pack, 2,000 applicants: a threshold at 14,000 lets 276 applicants in, for 1,408,293 more (1,370,853 to 1,445,733). The effect on enrolment is not detected, so no cost per student is given.

Limits to know:

- A simulation is static. A real change of rule may alter take-up, declared incomes or prices.
- The cost of a rule is what it grants: neither administration nor payments outside the rule are counted.
- A cost result is as good as the figures entered. They are listed; the engine cannot check them.

Not delivered in 12: the rule editor and the views of section 14.2 (milestone 14); event logs (M12-8); replicate weights (M12-7).

---

## 24. Decisions taken during milestone 13

Evidence library, answers with citations, qualitative material. One new dependency: `pypdf` (BSD-3-Clause, optional).

| # | Topic | What was done | Why |
|---|---|---|---|
| M13-1 | Storage | `library/` and `qualitative/` in the run directory, as files. No table was added to the database | Same choice as reviews and plans: the command line and the application read the same run |
| M13-2 | When a corpus is read | At preparation. Until now it was only located | The advisor needs the number of contributions, and contact details must be gone before anything else reads them |
| M13-3 | Declaring contributions | New roles `text` and `language`; `columns` gives the headers of the table; `names` gives files that list names to remove. Without a `text` role, each file is one contribution | The pack format of milestone 8 could not say which column holds the text. Packs that do not declare it still load |
| M13-4 | Identifier | A contribution is numbered by its rank. The identifier of the source file is not kept | Nothing in the run links a contribution to a person |
| M13-5 | Passages | Cut at headings and numbered parts, then in windows of 250 words with 50 in common. The section gives every level ("Chapter II, Article 4") | A quote is only useful with its place |
| M13-6 | Search: **departs from section 11.2** | Two rankings merged by rank. The score under which nothing is found is low on purpose, and a library of 40 passages or fewer that fits in the model's window is supplied whole | A question in French shares no word with an English decree. A wrong "Not found" misleads more than a question put to the model for nothing |
| M13-7 | Checks of an answer | Quotes of three words at least, found in the passage cited; the document's own spelling is what is stored. Figures as in section 11.2. A statement on causes, or that labels people, is replaced by the quote | What a document says about causes is the document's to say |
| M13-8 | Planted instructions | A passage that visibly speaks to a model is shown to people and not supplied. What no pattern recognises is limited by the checks on quotes | The pattern is a help, not the protection |
| M13-9 | From answer to finding | An analyst keeps an answer; each of its statements is a finding, decided on by a reviewer | One decision for one statement |
| M13-10 | Codebook | A label or a definition that repeats six words in a row of a contribution is refused. Examples may be quotations: they stay in zone A | Labels and definitions are printed in reports |
| M13-11 | Second pass: **departs from section 5.3** | On 100 contributions, with the codes listed in the opposite order. A notice under 0.60, not a refusal | At temperature 0 another seed changes nothing. The order of the list should not matter, and sometimes does |
| M13-12 | Agreement | Cohen's kappa by code, threshold 0.60 (Q11). Not assessed with fewer than 50 contributions, nor for a code that either coder gave to fewer than the minimum cell. The theme then stays a candidate: it cannot be accepted, and the review can be signed off without it | A kappa on so few cases means nothing, and would tell them |
| M13-13 | Languages | Agreement by language where the sample holds 50 contributions in it; a low one is a notice | The overall figure can hide a language that the model reads badly |
| M13-14 | Rare codes | Under the minimum cell there is no finding. The exported table shows the code with its count withheld | |
| M13-15 | Generated text | A claim that cites a theme holds the word "contributions" | A share of contributions is easily read as a share of the population |
| M13-16 | Commands | `library list, add, index, ask, keep` and `qual propose, approve, code, sample, agreement, read`. `library ask` prints its answer; `qual` prints counts only | A policy text is not personal data; a contribution is |
| M13-17 | Quotations | Analysts only (Q12), in a file of the run; each reading is noted there | The audit log of the application takes over with the view of milestone 14 |
| M13-18 | Review: **corrects milestone 10** | A decision is stored with a digest of the finding it was made on, and applies to that text only | A method that runs again could give the number of an accepted finding to another result |
| M13-19 | Evaluation matrix | New status: can be answered without a locked plan, not run yet | "Not planned" suggested that a plan was missing |
| M13-20 | Harness | `polisight llm eval-texts` on `reference/gold/texts.gold.yaml`: two invented texts, 18 questions of which 6 have no answer, 56 invented contributions in three languages | Section 13.3. The stub, which only matches words, fails it, and a careful reader passes: both are tested |

Limits to know:

- That a quote supports a statement is not checked. The reviewer reads both.
- The similarity under which a question is not put to the model was set without a real embedding model. The harness on real Gemma will show whether it is right.
- Removing contact details and a list of names does not make a text anonymous.
- Kappa on 100 contributions is itself uncertain. In a simulation it varied by 0.1 to 0.25 either way, more for rare themes: a value near 0.60 settles little.
- Correcting a codebook on the sample that measures it flatters the agreement. The user guide asks for a new sample; the application does not enforce it.

Not delivered in 13: the views to load documents, ask, code and read quotations (section 14.2, milestone 14); a check that the document cited as the source of a cost or of an intake field exists in the library.

---

## 25. Decisions taken during milestone 14

Milestone 14 is delivered in two pull requests, as milestone 10 was: **14a** (reports by question, matrix, recommendations, plug-ins) and **14b** (creation of a study in the browser, plan and rule editors, views of the library and of the qualitative material). No new dependency in 14a.

| # | Topic | What was done | Why |
|---|---|---|---|
| M14-1 | Which report | A study that declares questions gets the report by question. Without questions, the report of phase 1, unchanged | Section 14.3 |
| M14-2 | Answers in brief | Statements of accepted results, with their identifiers. Before the review, the state of the question only | A summary is what people quote |
| M14-3 | What cannot be concluded | Derived for each question: results that failed a check, effects not detected, work outside the plan, results not reviewed, and the limits that its results raise | It was a chapter at the end, far from the results |
| M14-4 | A result under several questions | Given in full once, then referred to | |
| M14-5 | Questions that the description of the population answers | They point to the chapter on the population, which keeps the content of phase 1 | Those findings name no question |
| M14-6 | Evaluation matrix | Computed again at each export; it holds questions, methods and identifiers, and no figure | It has to agree with the findings next to it |
| M14-7 | Decision-maker | Opens a study on its questions, sees accepted results only, and the state of every question | "Results await a reviewer" is not "nothing was found" |
| M14-8 | Recommendations: **added to section 14.4** | A reviewer can write one. It rests on accepted results and passes the checks on causes and labels; its figures are not checked | Without a language model there would be nothing to follow |
| M14-9 | Status | Starts at "proposed". All study roles record changes, decision-makers included: it is their decision to accept one. Dropping one asks for a reason | |
| M14-10 | History | Two append-only tables, protected by triggers as the audit log is. Schema version 2; an older database is brought to it when it is opened | |
| M14-11 | A basis that is gone | Computed when the list is read: a recommendation says which of its results are no longer accepted | |
| M14-12 | Plug-ins and the advisor: **added** | Rows P1 to P4: what the plug-in declares about data and assignment is checked. At best feasible on conditions, listed after the designs of the table, and refused at run time when the assignment is excluded | Section 4.2 asks for a plug-in to be advised, and no row could judge it |
| M14-13 | Example plug-in | A randomisation test, in `examples/plugin_method/`. The test lays it out as an installation does, then runs the commands | Section 4.2 |

---

## 26. Decisions taken during milestone 14b

Creation of a study in the browser, plan and rule editors, views of the library, of the contributions and of the names that matched nothing. No new dependency. Schema version 3 (table of drafts).

| # | Topic | What was done | Why |
|---|---|---|---|
| M14-14 | What a draft is | Declarations in one JSON document, saved as they stand, complete or not. Creating the study turns them into a `pack.yaml` read by the same loader as any other pack. A pack is never rewritten: creating again gives another pack and another study | A run is tied to the content of its pack |
| M14-15 | Upload: **departs from section 14.1** | Raw body of the request, written under the home of the instance with restrictive permissions, first bytes checked against the extension, hash and size in the audit log. 200 MB by file, 40 files by study. Administrators see names, sizes and dates and can delete; `--no-upload` refuses uploads | Q13. Section 14.1 said the data root, which the Compose stack mounts read-only. A form encoding would have needed one more dependency |
| M14-16 | Columns before identifiers are declared | Types, distinct counts and share of empty cells. No value. Yes and no are recognised from a closed list of words | Section 14.1 |
| M14-17 | Columns afterwards | Values shared by at least five rows, quartiles of numbers. A column that looks like contact details, or whose values are nearly all different, is not shown whatever was ticked, nor sent to the model | A box left unticked must not be enough to leak names |
| M14-18 | When a column was recorded: **added** | Asked for each column of a register, never assumed; a role that leaves no doubt fills it in. A characteristic used to compare units that was recorded after the policy is refused | In a first version the default was "before": a result entered the description of the population |
| M14-19 | Dry run | The whole preparation in a temporary directory that is deleted, with the counts of the journal. It also runs before the study is created | |
| M14-20 | Preparation steps offered | Eight of the closed vocabulary: range, ratio, relative change, years between dates, positive, equal to, keep rows, copy. The steps that types imply are written by the builder | The others need lists or tables, and remain in packs |
| M14-21 | Plan editor | Its forms come from the parameters that each method declares. The check is that of the lock, plus one: a group variable with more than ten values is refused before the lock | Once locked, a run holds only that plan |
| M14-22 | Analyses that stop | The page says so and lets the analyst run them again, or amend the plan in another run | "Locked" with no result told nothing |
| M14-23 | Rule editor | One level of "all" or "any". A deeper rule of a pack is kept and shown as declared | |
| M14-24 | Unmatched names | An analyst attaches a name to a unit, or says that none corresponds. Decisions stay in the encrypted vault and enter the identity of the next run, which takes those of the latest run that has some. They are taken, and corrected, in the latest run only. A unit takes one name of a file | A run is never changed |
| M14-25 | Coding on screen | One contribution at a time. Until the sample is finished, the server gives neither the agreement nor the contributions under a code | Both tell the person what the model answered. The command line had the same leak: corrected |
| M14-26 | Reading contributions | Analysts, on screen, recorded in the audit log with the code and the count | Q12 |
| M14-27 | Texts in two languages | Typed in the language of the interface. A French text stands for both until English is written | English is required by packs |

Limits to know:

- Not declared on screen, and left to packs: composite features, several segmentation spaces, price indices, event logs, topic modelling of a text column of the register, comparison pools in a separate file.
- Rules that flag identifiers read headers and formats in English, French and Arabic. They miss an identifier with an unusual name and repeated values: the analyst has to look at every column.
- What the local model proposes for columns was tested with the stub only. The harness does not score this task yet.
- Two analysts who edit the same draft at the same time overwrite each other: the last save wins.

