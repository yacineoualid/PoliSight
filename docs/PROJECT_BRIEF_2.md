# PoliSight phase 2: a general toolbox for public policy evaluation

Commit this brief as `docs/PROJECT_BRIEF_2.md`. `docs/PROJECT_BRIEF.md` stays valid except where this brief says a rule changes.

## Goal

PoliSight today answers one question well: who does a programme reach? It finds segments, atypical cases, cohort dynamics and themes in a registry of beneficiaries.

Phase 2 turns it into a toolbox for evaluating any public policy, before, during and after implementation. That includes policies with no list of beneficiaries: a tax change, a regulation, an infrastructure investment, an information campaign.

An evaluator should be able to:

1. describe a policy and be told which evaluation questions the available data can answer, with which design, and which questions cannot be answered;
2. run those designs with their diagnostics and obtain effect estimates that state their assumptions;
3. simulate alternative rules and weigh costs against effects;
4. draw on documents and qualitative material;
5. receive a report organised by evaluation question.

All of it runs on-premise, with the local model, as today.

Be ambitious on scope, and keep the standard of the existing code: every result is validated, reproducible and honest about its limits.

## State of the project

Read `docs/PROGRESS.md`, `docs/SPEC.md` and `CLAUDE.md` before anything else.

- The seven milestones of phase 1 are built and merged.
- The three checks listed under "Waiting for the author" in `docs/PROGRESS.md` have not been reported yet. The engine is verified against the thesis scripts on synthetic data only. Replication mode and the oracle tests are the regression baseline: do not change them, and keep them passing.
- The existing analysis (segmentation, anomalies, dynamics, text) becomes the first method module of the toolbox. Its behaviour does not change.

## Rules that change

Four rules of phase 1 would block a general evaluation tool. Each is replaced, not dropped.

| Phase 1 rule | Phase 2 rule |
|---|---|
| PoliSight does not estimate causal impact; no output is presented as a causal effect. | Effects are reported, but only as impact findings: produced by a registered impact design, stating estimand, design, assumptions, diagnostics and uncertainty, and accepted by a reviewer. Descriptive findings still may not be worded causally. |
| The counterfactual module is separate and its outputs never enter findings, exports, reports or LLM inputs. | That module becomes the base of the impact module and of the design advisor. Validated impact findings enter findings, exports, reports and evidence packs, always labelled with their design. |
| The LLM receives validated aggregate findings only. | Two inputs are added: policy documents that the evaluator loads into the evidence library, and qualitative material that a study declares, after contact details are stripped. Administrative rows are still never sent. The model is still local. |
| Evidence packs forbid causal wording. | Causal wording is allowed only in a claim that cites a validated impact finding and names its design and its interval. The linter enforces this claim by claim. |

Rules that do not change: no data leaves the network; minimum cell size on every output; no scoring, ranking or labelling of individual units; nothing case-specific in the engine; immutable runs; the data rules; LLM text is a draft until a reviewer accepts it; the process rules of `CLAUDE.md`.

Update `CLAUDE.md` and section 2 of `docs/SPEC.md` in the pull request that introduces impact findings, not before.

## Architecture changes

### Study model

- A `policy` section, filled at intake: what the policy is; who or what it applies to (units, places, everyone); when (dates, phases); how treatment is assigned (rule or threshold, phased roll-out, application and selection, randomisation, universal); objectives and intended outcomes; costs.
- Datasets of a declared shape: unit cross-section (today), unit-by-period panel, place-by-period panel, single time series, survey with sampling weights, event log, document corpus, qualitative corpus.
- New roles: treatment indicator and timing, outcome, running variable, cluster, period, weight, cost.
- Existing packs keep working unchanged, through a schema migration.
- Decide and document how the disclosure gate treats inputs that are already aggregates, such as published regional statistics.

### Method modules

Every method registers itself and declares: the evaluation questions it answers, the data shapes and roles it needs, its assumptions, its diagnostics with their thresholds, the finding kinds it produces, and the limits it raises. The design advisor reads this registry. A third party must be able to add a method as a plug-in without touching the engine.

### Findings and validation

- New finding kinds: impact estimate, design diagnostic, simulation result, cost result, document evidence, qualitative theme.
- The four filters stay. Define what each one means for each family of method.
- A result that fails its diagnostics is kept and shown as not credible. It is never hidden, and it cannot support a recommendation.

### Evaluation framework

- Theory of change, evaluation questions grouped by the six standard criteria (relevance, coherence, effectiveness, efficiency, impact, sustainability), indicators, and an evaluation matrix linking question, indicator, data, method and finding.
- An analysis plan that is locked, with a hash and a time, before outcomes are analysed. Deviations are recorded and printed in the report.
- Reports are organised by evaluation question.

## Modules to build

### 1. Design advisor

- From the policy intake and the data declared, it lists every registered design as feasible, feasible on conditions, or not feasible, with the reason and the data that would make it feasible.
- The judgement is a deterministic decision table, tested case by case. The LLM only helps fill the intake from a pasted policy text and explains the result in plain language.
- It reports the smallest effect the study could detect with the sample at hand.
- It says plainly which evaluation questions cannot be answered.

### 2. Impact designs

For unit-level data:

- randomised experiment;
- matching and weighting: the existing coarsened matching, plus regression adjustment, inverse-probability weighting and a doubly robust estimate, with a sensitivity analysis for unrecorded differences;
- difference in differences with several periods, an event-study view and a pre-trend test;
- staggered entry;
- regression discontinuity, sharp and fuzzy.

For aggregate data:

- synthetic control;
- interrupted time series;
- difference in differences on places.

Also: effects by subgroups declared in the plan, including the segments of the existing analysis.

### 3. Simulation and value for money

- What-if simulation of a rule change on unit data: who enters, who leaves, at what cost, with the incidence on equity dimensions. It is static, with no behavioural response, and says so. It states when it needs a population wider than current beneficiaries.
- Cost-effectiveness and cost-benefit analysis: costs by year, discounting, effects taken from validated impact findings or entered as labelled assumptions, uncertainty propagated by simulation, break-even effect size.

### 4. Evidence library and qualitative analysis

- Documents (laws, decrees, programme rules, past evaluations) stored locally, searched with embeddings from the local model server, and answered with citations to passages. "Not found in the documents" is a valid answer. PDF, Word, HTML and text; no OCR in this phase.
- Qualitative material (interviews, open survey answers, consultation submissions): coding against a codebook that a human approves, themes reported with counts under the minimum cell rule, quotations visible to analysts only. Report the agreement between LLM coding and a human-coded sample.

### 5. Set-up in the browser and workflow

- Creating a study without writing YAML: upload sources, map columns to roles with suggestions from the local model, build the pack, resolve the linkage review queue.
- Views for the intake, the advisor, the plan, each impact design, the simulator and the evidence library.
- A review workflow for impact findings, so that validated ones reach decision-makers.
- Recommendation tracking: owner, due date, status history.

## Statistical requirements for impact designs

- Every estimate states its estimand, population and period.
- Inference matches the level at which the policy was assigned. Use cluster-robust errors, and with few treated groups use permutation or bootstrap methods and say which.
- With staggered entry, use an estimator built for it. A two-way fixed-effects estimate may be shown only as a reference.
- Passing a pre-trend test does not prove parallel trends. The output says so.
- Regression discontinuity: local linear fit, data-driven bandwidth, bandwidth sensitivity, a density test for manipulation, continuity of covariates, and explicit handling of a discrete running variable.
- Synthetic control: rules for the donor pool, a threshold on pre-period fit, placebo tests in space and in time, leave-one-out.
- Interrupted time series: autocorrelation and seasonality modelled, a minimum number of points before the change, and concurrent events listed as a limit.
- One primary outcome per question, declared in the plan. Other outcomes and subgroups are corrected for multiple testing or labelled exploratory.
- Prefer a maintained, permissively licensed library to a hand-written estimator. Wrap it and test the wrapper. Check licences with `tools/check_licences.py`.

## Verification

All development uses synthetic data with a planted truth. Give the command and its output, as before.

- Recovery: each estimator recovers the planted effect within a stated tolerance.
- Coverage: over repeated simulated datasets, the stated 95 % intervals contain the truth at close to the stated rate, and with no planted effect the false-positive rate stays near its nominal level.
- Diagnostics: a planted violation is caught. A planted pre-trend fails the pre-trend test, a manipulated running variable fails the density test, a poor pre-period fit blocks the synthetic control.
- Oracle: where an established open-source implementation exists, use it as a development-only reference, the way the thesis scripts are used today.
- Advisor: a test for each row of the decision table.
- Generality: three new synthetic study packs run end to end with no engine change: a regulation observed through a place-by-period panel with no beneficiary list, a rule with an eligibility threshold, and a phased roll-out.
- Guardrails: causal wording is refused on a descriptive finding and accepted on a validated impact finding. Document answers cite passages that exist.
- Every phase 1 check keeps passing: oracle, determinism, disclosure, no egress (now including embeddings), generality, packaging.

## Out of scope for this phase

Design the method interface so that these can be added later as plug-ins: monitoring alerts and forecasting, process mining, maps and satellite imagery, network analysis, machine-learning record linkage, effect heterogeneity by machine learning, federated analysis, single sign-on, generation in Arabic, OCR.

## How we work

Session 1: read the project, then write `docs/SPEC_PHASE2.md` and stop for my review. No product code before I approve it. The specification contains:

- the method interface and the registry;
- the new schemas (policy intake, dataset shapes, findings, analysis plan, evaluation matrix) and the pack migration;
- the advisor's decision table;
- for each estimator: the statistical choices, the library chosen and its licence;
- the exact changes to `CLAUDE.md` and to section 2 of `docs/SPEC.md`;
- the plan for the interface;
- open questions for me.

Then one milestone at a time, numbered after phase 1, each ending with passing checks, a pull request and an update of `docs/PROGRESS.md`:

8. Foundations: study model, method registry, finding kinds, evaluation framework, analysis plan. The existing analysis registered as the first method.
9. Design advisor.
10. Impact designs on unit-level data, and the review workflow for impact findings.
11. Impact designs on aggregate data.
12. Simulation and value for money.
13. Evidence library and qualitative analysis.
14. Set-up in the browser, new views, reports by evaluation question, recommendation tracking, plug-in documentation.
