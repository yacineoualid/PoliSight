# Progress

## Done

Session 1 (specification): approved by the author. Pull request 1.

Milestone 1 (engine core)

- `src/polisight/core`: study-pack schema and loader, journal and audit, run registry.
- `src/polisight/prep`: ingestion with whitelist, closed vocabulary of cleaning and derivation operations, linkage with review queue, vault and pseudonymisation, encoding plug-in, spaces, attrition report, pipeline runner with product and replication modes.
- `packs/dz_startup_label`: the Algerian study pack.
- `src/polisight/synth`: synthetic generator for that pack, with the defects of the real files and a planted structure.
- CLI: `polisight synth`, `polisight prepare`, `polisight replicate` (preparation targets).
- Tests: 51, including the oracle (identical to the unchanged thesis script on synthetic data) and determinism. Run on Python 3.11 and 3.13 with the locked versions.
- Project files: `pyproject.toml`, `requirements.lock`, CI workflow, `README.md`, `LICENSE`, `SECURITY.md`, `CITATION.cff`, `docs/DEPENDENCIES.md`.
- Decisions that differ from the specification sketch: `docs/SPEC.md` section 14.

Milestone 2 (analysis)

- `src/polisight/analysis`: k-selection table, stability under resampling (with a held-out figure), triangulation of three methods, robustness on principal components, borderline units, profiles on original variables, anomaly detection inside segments with two-of-three concordance, sensitivity band and artefact report, cohort composition with stock against flow, survival signal by cohort, selection contrast, topic model with language detection and comparison with the official nomenclature, projection for inspection.
- `src/polisight/findings`, `src/polisight/validation`: findings with statistics, four filters, evaluation functions, limits, provenance; minimum cell applied to every statistic; rejected structures kept.
- CLI: `polisight analyse`; `polisight replicate` now covers preparation and analysis (`--preparation-only` for the short table).
- Tests: 97. The analysis oracle compares replication mode with the four unchanged `ch6_*.py` scripts on synthetic data: identical. Determinism now covers preparation and analysis.
- Dependencies added: scikit-learn, scipy (runtime); umap-learn (optional extra); matplotlib and umap-learn in development, because the thesis scripts import them.
- Decisions: `docs/SPEC.md` section 15.

Recovery of the planted structure on synthetic data (700 units, product mode, `test_planted_structure_recovered`):

- Retained k is 4 (stability 0.999), although five profiles are planted. ARI between planted profiles and segments is 0.16: the profiles overlap by construction (mean silhouette 0.13) and the segments follow the variables that separate best (region, sector). The two profiles planted on opposite sides never share a segment.
- Accumulators of instruments: 5 of 8 flagged as atypical, against 3 % of the other units.
- Extreme growth pairs: 2 of 2 flagged in the documented space, 0 of 2 in the full space (growth is not a variable of the full space).
- Rising topic: found as the only steady rise across complete cohorts.

To decide: whether the synthetic generator should plant profiles that separate more clearly, so that the demonstration study shows five segments. The engine is unchanged either way.

Milestone 3 (disclosure gate and reports)

- `src/polisight/disclosure`: the gate (`protect`: merging of small categories, primary, complement and secondary suppression, quantile rule, dependent statistics), the export step (20 tables, findings, manifest with hashes) and an independent scan of the finished exports.
- `src/polisight/reports`: a report built once per language (English, French) from the exports and rendered to HTML (one self-contained file), Word and PDF, with a methods annex. No language model is involved.
- CLI: `polisight report --pack <pack> --run <run> [--lang en fr] [--format html docx pdf]`.
- Changes to milestone 2 code: a finding's sentence is withheld when a figure it states is withheld; the structure sentence follows the robustness filter; limits have French wording.
- Tests: 152. `pytest -m disclosure` (43 tests) scans every export, on the demonstration study and on a population of 120 units where most cells are small.
- Dependencies added: python-docx (runtime); weasyprint (optional extra `pdf`).
- Decisions: `docs/SPEC.md` section 16.

Known limits, stated in section 16: the gate protects each table and its named totals but does not search for combinations across different tables (M3-9); PDF output is not byte-identical across runs (M3-12); Word reports have no figures (M3-10); numbers use a decimal point in French too (M3-11).

Milestone 4 (local language-model layer)

- `src/polisight/llm`: egress guard (`egress`), client of OpenAI-compatible servers without SDK (`client`), evidence packs built from `exports/findings.json` (`evidence`), versioned prompts (`prompts/`), output schemas (`schema`), number reader (`numbers`), wording linter in English, French and Arabic (`lint`), guardrails (`guardrails`), generation with one repair then fallback, drafts and review (`generate`), stub server (`stub`), evaluation harness (`eval`), server check (`doctor`).
- CLI: `polisight llm doctor | draft | review | eval | stub`. All print counts and identifiers, never generated text (except `eval --show-text`).
- Pack: `llm.policy_terms` and `llm.unit_nouns` (vocabulary of the case for the wording rules).
- `tools/build_gold_evidence.py` writes `reference/gold/dz_startup_label.evidence.yaml` from the public aggregate outputs and the published values, under the minimum cell rule.
- Tests: 177 (25 new). `pytest -m guardrails` (18 tests), `pytest -m no_egress` (also run by CI inside a loopback-only network namespace), and evidence packs added to `pytest -m disclosure`.
- No dependency added.
- Administrator and reviewer notes: `docs/LLM.md`. Decisions: `docs/SPEC.md` section 17.

Not delivered in milestone 4, with reasons in section 17: the start-up check that Ollama cloud features are disabled (no API exposes it; `llm doctor` prints the remedy, M4-3); the `setup_suggestion` task (needs the study set-up step of milestone 5, M4-8); accepted drafts are not yet inserted in reports (review screen and audit log are milestone 5, M4-16); generation in Arabic (M4-22).

To decide (M4-18): the minimum cell rule withholds from the harness evidence four published figures, among them the +190 % median growth of the 7 atypical cases of the documented space, which gold points I10 and C4 expect. Either the rule stays as it is and those gold points drop the figure, or the author states that this figure may be shown.

Milestone 5 (web application)

- `src/polisight/store` (accounts, sessions, studies, runs, jobs, settings, audit log; SQLite or PostgreSQL), `src/polisight/jobs` (queue and one worker thread), `src/polisight/api` (FastAPI). The library imports none of them.
- Library: `validation/review.py` (decisions of the expert reviewer as an append-only history next to the immutable run, sign-off), `analysis/compare.py` (two runs side by side, agreement of their segmentations through both vaults). `llm.generate` now drafts from reviewed findings.
- Roles: administrator (accounts, audit log, model server; no study content), analyst, reviewer, decision-maker (signed-off runs, validated findings and accepted texts only). No route serves unit-level data.
- Interface in `web/` (React, TypeScript, Vite; no chart, router or component library): study set-up, data quality, structure, atypical cases, dynamics, text, findings and review, insights and recommendations on three horizons, reports, run comparison, administration. English and French.
- CLI: `polisight serve`, `polisight admin create-user`.
- Tests: 194 (17 new). `tests/test_web.py` (roles and zones, review, drafts, comparison, `test_audit_log_complete`, append-only triggers, no foreign address in the interface) and `pytest -m e2e` (`web/e2e/demo.cjs`: the demonstration study in a headless browser, 40 expectations, in English and French, zero request to another origin). CI has a second job that builds the interface and runs the browser test.
- Dependencies added: fastapi, uvicorn, sqlalchemy (optional extra `web`), httpx (tests); react, react-dom, vite, typescript, playwright on the Node side.
- Decisions: `docs/SPEC.md` section 18.

Not delivered in milestone 5, with reasons in section 18: source upload and pack editing in the browser, and the `setup_suggestion` task that depends on them (M5-6); unit-level views in the browser, among them the linkage review queue and scatter plots (M5-5); reports regenerated from reviewed findings with accepted drafts inserted, so reports are not offered to decision-makers (M5-10); editing a draft in the browser (accept and reject only; `polisight llm review` edits); single sign-on (M5-4); database migrations and the interface inside the wheel (M5-2, M5-16, milestone 6). Engine-side wording (questions for the reviewer, reasons of rejection, table and column names) is shown in English in the French interface (M5-14).

Milestone 6 (packaging, second study pack, open-source files)

- `packs/training_jobseekers` with `src/polisight/synth/training_jobseekers.py`: a fictional second case (individuals, three CSV files, English text). It runs end to end with the same engine. On 900 synthetic units: 4 segments, stability 0.985, 28 atypical cases, 15 findings, disclosure scan PASS.
- Two general defects found by the second pack and fixed in the engine (anomaly detection on a segment smaller than its neighbourhood; a finding about several languages on single-language text). On the first pack the oracle and determinism tests pass unchanged.
- Reports written again after the sign-off, from reviewed findings and accepted texts (`<run>/reviewed/`); decision-makers can download them.
- `polisight demo` (single machine, synthetic data, four accounts); schema version in the database; the interface inside the wheel.
- `Dockerfile`, `compose.yaml` (application and PostgreSQL, password as a file secret, database on an internal network), `requirements-runtime.lock`, `tools/smoke_test.py`, `tools/build_offline_bundle.py`, `tools/check_licences.py`.
- `docs/ADMIN_GUIDE.md`, `docs/USER_GUIDE.md`, `README.fr.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, issue and pull request templates.
- Tests: 208 (14 new): `pytest -m generality`, `pytest -m packaging`, reports after review. CI has a third job, `packaging`: image build, Compose stack, demonstration, smoke test with a new run.
- Dependency added: psycopg (optional extra `postgres`, LGPL-3.0, recorded exception).
- Decisions: `docs/SPEC.md` section 19.

What was checked where:

- In the development sandbox: the stack was started with Compose from an image built without the system PDF libraries (the sandbox cannot reach the Debian package host), the demonstration was loaded and `tools/smoke_test.py --new-run` printed PASS on PostgreSQL; the audit log refused `UPDATE` and `DELETE` on PostgreSQL; the offline bundle without images was installed with `--no-index` and ran the demonstration.
- In CI only: the image built from the committed `Dockerfile` as it is, PDF writing inside the image.
- Not checked anywhere: `docker load` of a bundle with images on a second machine; an image for another architecture.

Not delivered in milestone 6 (section 19): French translation of the two guides; a Compose default that blocks outbound traffic of the application container (the guide says how to do it at the host firewall); an Ollama overlay; signed images.

Milestone 7 (counterfactual-readiness module)

- `src/polisight/counterfactual`: readiness for an impact evaluation (stratification by segment, cohort calendar, comparison pool, outcome after and before entry, overlap) and, only when a comparison pool and an outcome after entry exist, a matched comparison and a difference in differences with their assumptions, a balance table and figures by segment.
- Separate by construction: its own package, its own directory in the run (`counterfactual/`), its own label, its own route and tab (analysts and reviewers). A test hashes the run directory before and after: nothing else changes. Nothing of it reaches findings, exports, reports or the language layer.
- Pack section `counterfactual:`. The first pack declares nothing: the module lists what is missing and produces no estimate, which is the situation of the thesis. The second pack declares a waiting list and an employment outcome.
- CLI: `polisight counterfactual --pack <pack> --run <run> [--data <directory>]`.
- Synthetic demonstration (second pack, 900 units, planted gain 1.31 months among the units whose outcome is observed): raw difference +2.18, matched +1.74, difference in differences +1.26, matched difference in differences +1.24. The designs disagree because the generator plants a gap that no file records; the note says how to read that.
- Tests: 220 (12 new): `pytest -m counterfactual` and two API tests. The browser test opens the new tab.
- Decisions: `docs/SPEC.md` section 20.

Not delivered in milestone 7 (section 20): several periods before entry and a pre-trend test, staggered-entry estimators, propensity-score or regression adjustment, sensitivity analysis, a review workflow for the design, the note as Word or PDF.

Correction to milestone 6: the figures first written for the second pack (3 segments, stability 0.991, 25 atypical cases) came from an earlier state of its synthetic generator. The committed generator gives 4 segments, stability 0.985 and 28 atypical cases; the line above and pull request 7 were corrected.

After milestone 7 (at the author's request)

- French versions of the two guides: `docs/ADMIN_GUIDE.fr.md`, `docs/USER_GUIDE.fr.md`, with the wording of the French interface. The English user guide named several tabs differently from the interface; corrected. A test keeps the commands, the settings and the section structure of both languages identical.

Phase 2, session 1 (specification)

- `docs/PROJECT_BRIEF_2.md` committed: PoliSight becomes a general toolbox for policy evaluation (milestones 8 to 14).
- `docs/SPEC_PHASE2.md` written, for the author's review: study model (policy intake, dataset shapes, roles, pack version 2 and its migration, aggregate inputs and the disclosure gate), method interface and registry, finding schema 2 and the four filters by family, evaluation framework and locked analysis plan, the advisor's decision table, the statistical choices and library of each estimator with licences read from the package index, simulation and value for money, evidence library and qualitative analysis, the exact changes to `CLAUDE.md` and to section 2 of `docs/SPEC.md` (to be made in milestone 10, not before), the interface plan, verification, milestones, 17 open questions.
- No product code. Libraries were looked up and their archives listed, not installed.
- Finding of the licence check: no permissively licensed regression-discontinuity library exists in Python (`rdrobust`, `rddensity` are GPL-3.0-only), so that estimator is to be written in the engine and checked against them as development-only references (question Q5).

The author approved the specification with the proposed defaults of its section 17 (all seventeen questions). Pull request 11.

Milestone 8 (foundations of phase 2)

- Pack schema version 2 (`core/policy.py`, `core/datasets.py`, `core/evaluation.py`, `core/migrate.py`): policy intake, declared datasets with shapes, roles and disclosure status, theory of change, questions and indicators. Version 1 packs are upgraded in memory and their files are never rewritten.
- A study may have no unit registry. `prep/datasets.py` prepares place panels and time series (shape checks, gaps, duplicates, treatment reversals) and applies the rule for aggregate inputs: public aggregates cite their publication, derived aggregates lose the rows under the minimum cell.
- `polisight.methods`: declaration of a method, registry with plug-in discovery, context (declared roles only, own directory, minimum cell on every statistic), runner. The exploratory analysis is registered as `structure.exploratory` and gives identical artefacts.
- Findings: families, impact block, status `not_credible`, filters built from diagnostics. Findings of the exploratory analysis keep their exact content.
- `polisight.evaluation`: analysis plan (lock with hash and time, amendment, diff, deviations) and the evaluation matrix of a run.
- Third pack `clean_air_regulation` (fictional regulation on places, no beneficiary list) and its generator with a planted effect.
- CLI: `polisight methods list`, `polisight run --method`, `polisight plan lock | show | diff`, `polisight intake check`, `polisight pack upgrade`; `polisight prepare` no longer needs `--vault` for a study without a unit registry.
- Tests: 252 (30 new in `tests/test_foundations.py`): `pytest -m migration`, `pytest -m registry`, `pytest -m plan`, plus new cases under `disclosure` and `determinism`.
- No dependency added. Decisions, and the three places where the build differs from the specification text (M8-5, M8-14, M8-20): `docs/SPEC_PHASE2.md` section 18.

Evidence that the existing packs are unchanged: on the same data files and the same commit, the 142 artefacts of the two shipped packs (preparation, analysis, exports, HTML reports) and of a replication run have identical SHA-256 before and after the milestone.

Not delivered in milestone 8 (section 18): preparation of unit panels, surveys and event logs; reading of corpora; the advisor's verdicts; reports by question; database tables and views for plans; the installable example plug-in. A study without a unit registry is not offered in the web interface yet.

Milestone 9 (design advisor)

- `polisight.advisor`: facts (intake and counts), the decision table (65 rows, each with reason and remedy in English and French), thresholds, minimum detectable effect, advice by design and by evaluation question. `polisight advise`; `evaluation/advice.json`; the evaluation matrix carries the verdicts.
- Unit panels are prepared: pseudonymised identifiers, correspondence in the vault, table in zone A.
- Packs `study_grant_threshold` (threshold rule, partial take-up, unit registry) and `school_meals_rollout` (phased roll-out by district, unit panel, consultation), each with a generator and planted effects.
- Language layer: `polisight llm intake` (proposals for the intake, each quoting the text) and `polisight llm explain` (explanation of the verdicts that cannot change them); the stub answers both.
- Web application: a "Design advisor" tab for analysts and reviewers, route `/api/runs/{id}/advice`.
- Verdicts on the shipped packs (synthetic data): regulation on places: difference in differences on places, synthetic control and interrupted series feasible on conditions, six treated places so resampling inference; threshold rule: fuzzy discontinuity preferred to matching; roll-out: staggered entry feasible, plain difference in differences not; second pack: matching and difference in differences on conditions, with the six readiness conditions of milestone 7 unchanged; first pack: no impact design, and what to collect.
- Tests: 335 (83 new): `pytest -m advisor` (81 in `tests/test_advisor.py`), one API test, one changed test of milestone 8.
- No dependency added. Decisions: `docs/SPEC_PHASE2.md` section 19.

Not delivered in milestone 9 (section 19): the smallest detectable effect of a synthetic control and of an interrupted series; the intake form in the browser.

Milestone 10a (first impact designs, review of effects)

- Pull requests 11 and 12 are merged; milestone 9 is pull request 13.
- `polisight.impact`: randomised experiment (strata, clusters, treatment received, randomisation test) and matching and weighting (regression, weighting, doubly robust, exact cells, sensitivity analysis). Both run only under a locked plan and only when the advisor finds the design feasible.
- Effects are impact findings with estimand, interval, diagnostics, assumptions and smallest detectable effect. A failed decisive diagnostic gives `not_credible`, which nobody can accept.
- Review: a checklist of seven questions, optional second signature, new results reopen a signed review. Reports have a section on effects and one on deviations from the plan.
- Language layer: causal wording only in a claim that cites a validated effect and gives its design, interval, direction, period and population. Effects not yet validated are not sent.
- Web: the analyst locks and runs the pack's proposed plan; findings show the interval, diagnostics and assumptions.
- `CLAUDE.md` and section 2 of `docs/SPEC.md` changed as approved in `docs/SPEC_PHASE2.md` section 12, with one transitional line on the readiness module.
- Pack `reminder_letter_trial` (fictional trial); `training_jobseekers` moved to schema version 2, same data and analysis.
- New dependency: statsmodels 0.15.0 (BSD-3-Clause), with patsy, formulaic, interface-meta, wrapt; both lock files regenerated.
- Tests: 359 (24 new here): `recovery`, `coverage`, `diagnostics`, `impact`, a second browser test. Coverage table and decisions: `docs/SPEC_PHASE2.md` section 20.
- Known limit, on synthetic data: matching on the second pack stays too high (1.49 for a planted 1.33) even when it adjusts for the outcome before entry, and no diagnostic shows it (M10-5).

Milestone 10b (comparisons over time and around a threshold; end of the readiness module)

- Pull requests 14 (milestone 10a) and 15 (this milestone) are merged.
- `polisight.impact`: `impact.did` (one entry date, estimates by period, panel or one measure before and one after), `impact.staggered` (several entry dates, two-stage estimator checked by a cohort-by-period one), `impact.rd` (local linear with robust interval, full or partial take-up; a window when the score has few values). All under a locked plan, with decisive diagnostics.
- The package `polisight.counterfactual` is gone: what is ready for an evaluation is in the design advisor (`advisor/readiness.py`), estimates are registered designs. The transitional line of `CLAUDE.md` is removed.
- Reports and interface: estimates by period since entry, outcome around the cut-off. Studies without a register now work in reports, web application and `polisight demo --pack`.
- Packs `study_grant_threshold`, `school_meals_rollout` and `training_jobseekers` propose these designs; their README gives the commands from synthetic data to the report.
- The estimators agree with `pyfixest`, `rdrobust`, `rddensity` and `wildboottest` (`tests/test_oracle_impact.py`, lock file and CI job of their own). No new run-time dependency.
- Departures from the approved specification, all in section 21 of `docs/SPEC_PHASE2.md`: pyfixest is not a run-time dependency (M10b-1), the test of earlier trends (M10b-3), the window of a score with few values (M10b-9). One correction of milestone 9: the smallest detectable effect of a discontinuity (M10b-12).
- Tests: 382 (`tests/test_designs.py`, `tests/test_readiness.py` and `tests/test_oracle_impact.py` are new). Coverage of 95 % intervals over 2,000 datasets per scenario: 0.927 to 0.956 across 15 estimators.

Decided by the author: the estimators stay in the engine and pyfixest is a CI reference only (M10b-1, question Q6).

Milestone 11 (designs on places and series)

- `impact.synthetic_control`: weights on the periods before the start, placebo inference over the untreated places, leave-one-out, test at an earlier date. `impact.its`: level, trend and seasons with autocorrelated errors, comparison series, transition period, declared events as limits. `impact.did` and `impact.staggered` work on panels of places; under five treated places or clusters, the treated ones are drawn again.
- Advisor: smallest detectable effect of both designs, from data before the start only; row S2d (several start dates); a question is judged on the datasets that hold its outcomes.
- Reports and interface: observed against comparison or projection, weights of the comparison places.
- Pack `clean_air_regulation` runs end to end with three designs; its README gives the commands.
- The weights agree with `pysyncon` (`tests/test_oracle_impact.py`). No new run-time dependency.
- Departures from the approved specification, all in section 22 of `docs/SPEC_PHASE2.md`: pysyncon is a CI reference only (M11-1), the interval and the placebo statistic of a synthetic control (M11-3, M11-4), the errors of a series (M11-8). Corrections of earlier milestones: M11-14, M11-16, M11-18.
- Tests: 399 (`tests/test_aggregates.py` is new). Coverage of 95 % intervals over 2,000 datasets per scenario: 0.927 to 0.973 across 20 estimators.

Decided by the author: pysyncon is a CI reference only (M11-1), like pyfixest. Pull request 16 is merged.

Milestone 12 (rule changes and value for money)

- `core/rules.py`: eligibility rules and amounts as data. `simulation.rule_change`: who would enter and leave, composition, cost, on a register or a weighted survey.
- `economics.cost_effectiveness` and `economics.cost_benefit`: constant prices, discounting, perspective, 10,000 draws, break-even points. They use only an accepted effect, and fall with it. An entered effect gives a labelled scenario.
- Commands `simulate`, `cost` and `review`. In the web application, an analysis that needs an accepted effect waits and runs after the review.
- Surveys are prepared (weights, strata, clusters). Event logs are not: no method reads them (M12-8).
- Packs `study_grant_threshold` (simulation, cost-effectiveness) and `school_meals_rollout` (cost-effectiveness, cost-benefit); their README gives the commands.
- Decisions: `docs/SPEC_PHASE2.md` section 23. Departures: M12-3, M12-8, M12-13. Correction of milestone 9: M12-20.
- Tests: 417 (`tests/test_economics.py` is new). No new dependency.
- Local checks now run in environments that match `requirements.lock` exactly, on Python 3.11 and 3.13.
- Merged as pull request 17.

Milestone 13 (evidence library and qualitative material)

- `src/polisight/library`: documents read (PDF, Word, HTML, text), passages, search by words and by meaning, answers that quote. Every quote and figure is looked up again; otherwise "Not found in the documents". Findings by `library.documents`.
- `src/polisight/qualitative`: contributions without contact details or listed names, codebook approved by a person, coding with that closed list (resumable, seeded), agreement with a person's coding of a random sample, findings by `qualitative.themes`. No quotation leaves zone A.
- Embeddings in the model client, the stub and `llm doctor`. `llm eval-texts` scores a model on both tasks with invented texts.
- Commands `polisight library` and `polisight qual`; report sections and interface views of both kinds of finding. Loading, asking and coding from the browser come with milestone 14.
- Correction: a review decision applies only to the text it was made on (M13-18).
- Decisions: `docs/SPEC_PHASE2.md` section 24. Departures: M13-6, M13-11.
- Merged as pull request 18.
- Tests: 461 (`tests/test_library.py` and `tests/test_qualitative.py` are new). One new dependency, `pypdf` (BSD-3-Clause).
- The thesis pack gives the same 87 files as before this milestone, compared in one environment.

Milestone 14a (reports by question, recommendations, plug-ins)

- `evaluation/answers.py` derives what the study says on each question; `reports/questions.py` writes the report from it. `exports/evaluation_matrix.csv`.
- Web: tabs *Questions* and *Policy*, page *Recommendations* (append-only history, export), database schema version 2.
- `docs/PLUGINS.md`, `examples/plugin_method/`, rows P1 to P4 of the advisor for methods of plug-ins.
- Decisions: `docs/SPEC_PHASE2.md` section 25.
- Merged as pull request 19.
- Tests: 485 (`tests/test_questions.py`, `tests/test_followup.py`, `tests/test_plugins.py` are new). No new dependency.

Milestone 14b (work in the browser)

- `src/polisight/builder`: uploaded files, description of columns, draft to study pack, dry run. `prep/review.py`: decisions on names that matched nothing, applied to the next run. `llm/setup.py`: roles of columns.
- `src/polisight/api/{drafts,plans,texts}.py`; web `Builder.tsx`, `PlanEditor.tsx`, `rules.tsx`, `Texts.tsx`. Schema version 3.
- Browser test `web/e2e/workbench.cjs`: a trial from upload to effect in English, a study with files attached by name and a simulated rule in French, contributions coded by hand, documents, uploads seen by an administrator.
- A pack written from the screen gives the same units and the same effect as the hand-written pack `reminder_letter_trial` (`tests/test_builder.py`).
- Correction of milestone 13: nothing shows what the model coded while a person codes the sample (M14-25).
- Decisions and limits: `docs/SPEC_PHASE2.md` section 26. No new dependency.
- Merged as pull request 20.
- The thesis pack gives the same 87 files as before this milestone, compared in one environment with the same vault key.
- Tests: 514 (`tests/test_builder.py` and `tests/test_workbench.py` are new).

Phase 3 specification

- `docs/SPEC_PHASE3.md`, approved with its defaults: a language layer that works with a real Gemma (15), texts by evaluation question in five templates (16), PoliSight on one computer (17), a setup assistant with a quality test (18). Three rules of `CLAUDE.md` change, each in the milestone that section 9 names.
- First trial with real models: Gemma 4 E2B and E4B on a processor, with invented data and public aggregates only. On a large request they gave no usable text.

Milestone 15 (a language layer that works with a real Gemma)

- `llm/client.py`: thinking switched off, real size of requests, cut answers named. `llm/evidence.py`: evidence asked again in two halves. `llm/schema.py`: identifiers by list. `llm/effects.py`: false alarms corrected. `llm/doctor.py`: a request of real size.
- Progress, time left and stop for the work on the model (`jobs/queue.py`, route `/api/jobs/{id}/stop`).
- The stand-in has a window and the five behaviours seen on real servers.
- Decisions and tables: `docs/SPEC_PHASE3.md` section 13. No new dependency, no change of the database.
- Merged as pull request 22.

Milestone 16 (texts by evaluation question)

- `src/polisight/readings`: five templates by type of question, points to consider by kind of policy, sentences and scale by rules, assembly, storage next to the run. YAML files in both languages; `docs/TEXTS_BY_QUESTION.md` is built from them.
- `llm/readings.py`: one short request by question, each sentence checked with the mention that PoliSight writes after it. `polisight llm readings`.
- `api/readings.py`, job `readings`, `web/src/Readings.tsx`: draft, accept, edit, reject, points to consider, recommendation from a point. Reports: the text under each question, the brief answer in the summary.
- Study packs: section `readings`.
- Corrected on the way: the limit "expert review has not taken place" was still printed after the review.
- Decisions and measures: `docs/SPEC_PHASE3.md` section 14.
- Merged as pull request 23.

Milestone 17 (PoliSight on one computer)

- `src/polisight/personal.py`, `api/personal.py`, `web/src/Personal.tsx`: `polisight personal`, first start with a one-time code, role `evaluator` (personal mode only), demonstration, stop from the application.
- "Analysis and review by the same person" in the reports and on the pages of the study, worked out result by result from the names (`validation/review.py`).
- `installer/windows`, `tools/build_windows.py`, workflow `windows`: installer built, installed, used from the first start to a report, removed; tests on Windows. First version tried: 75 MB to download, 345 MB installed.
- `setup.py`, `shipped.py`, `requirements-personal.lock`, job `package`: the package holds the interface and the packs.
- `docs/PERSONAL_GUIDE.md` in both languages; section 13 of the administrator guide for the IT department.
- Decisions: `docs/SPEC_PHASE3.md` section 15.
- Merged as pull request 24.

Milestone 18 (assistant of the language model)

- `src/polisight/setup`: list of files with their fingerprints, look at the computer, closed list of sites, download that resumes, folder for a computer without internet access, page of the assistant. `polisight setup`.
- `src/polisight/engine.py`: the private engine, started and stopped by PoliSight, offline by its own log. The uses offered follow the verdicts (`jobs/queue.py`).
- `src/polisight/llm/quality.py`, `quality.yaml`, `quality_texts.yaml`: the short test, `polisight llm test`.
- `web/src/Setup.tsx`; card "Language model" on the page "This computer"; "read closely" next to the drafts.
- Installer: entry in the menu, offer at the end, model deleted with the program. Workflow `real-gemma`.
- Tests: 606 at the merge (`tests/test_setup.py` is new). The thesis study gives the same results: 57 files, 51 identical, the others differ by code version, run and date.
- Decisions and measures: `docs/SPEC_PHASE3.md` section 16.
- The README was rewritten in both languages around its two uses (one computer, a server), the texts by question and the local model as it was measured, with new screenshots (`web/e2e/screenshots.cjs`).

Milestone 19 (planning before the data)

- `src/polisight/planning`: what is expected, version by version; the facts that the advisor's table reads; the size of the study from figures that carry their source; the data to ask for; the protocol, its seal, and the comparison once the data are there.
- `src/polisight/advisor/drift.py`: the smallest detectable effect of designs over time, from the drift of the outcome and the weights of the estimator. The advisor uses it too: the figure was too optimistic for an outcome that moves slowly.
- `src/polisight/api/planning.py`, `web/src/Planning.tsx`: pages "Expected data", "Designs and size", "Protocol", and "Since the protocol" next to the analysis plan. Database version 4 (sealed protocols).
- Report: "What changed since the protocol", for a study that had one. The others are unchanged.
- Tests: `tests/test_planning.py` (30, new), `web/e2e/planning.cjs`. `tools/planning_study.py` gives the table of the milestone.
- Version number: `0.2.0.dev0`, with draft release notes.
- Decisions and measures: `docs/SPEC_PHASE4.md` section 13.

Milestone 20 (evidence along the theory of change)

- `src/polisight/evaluation/theory.py`: what an accepted result says of a link or of a factor, the reviewer's decision, the state of each link, what is refused. History in `<run>/evaluation/theory.json`.
- `src/polisight/readings/how.py`, `templates/how.yaml`: the text of a question on how the policy works, by rules only. `src/polisight/reports/theory.py`: the drawing with signs and the tables of the report.
- `web/src/Theory.tsx`; three routes in `api/study_views.py`. No new library, no change of the database.
- `clean_air_regulation` and `school_meals_rollout` ask how the policy works (EQ5).
- Tests: `tests/test_theory.py` (24, new); `web/e2e/texts.cjs` places, refuses, accepts and reads evidence in both languages.
- Decisions: `docs/SPEC_PHASE4.md` section 14. Milestone 20 was started without the pause foreseen after milestone 19, at the author's request.

Milestone 21 (a review from another computer)

- `src/polisight/exchange/`: `declared.py` (what a reviewer needs of the declarations), `package.py` (the review file: closed list of parts, hashes, scan at both ends, opening), `answer.py` (signed answer, checked and recorded whole), `keys.py` (one pair of keys by installation, a code of sixteen characters).
- `core/pack.py` opens a study by its declarations alone (`declared.json`). `api/exchange.py`: routes of personal mode, and the closed list of what may be asked of a received study. Database version 5: `received_studies`, `colleagues`, both append-only.
- `web/src/Exchange.tsx`, tab *Review by a colleague*; *Open a review request* on the page of studies.
- Tests: `tests/test_exchange.py` (35, new); `web/e2e/exchange.cjs` with two installations.
- Decisions: `docs/SPEC_PHASE4.md` section 15.

Milestone 22 (the tools that evaluators already use)

- `src/polisight/prep/formats.py`: Stata, SPSS and Parquet read in a process of their own, with a limit of time and memory, and given back as a CSV file would be. `prep/ingest.py`, `builder/columns.py`, `builder/files.py` and `qualitative/corpus.py` use it. Excel 97 goes the way of `.xlsx`.
- `src/polisight/reports/workbook.py`, `api/downloads.py`: tables as Excel or CSV, the workbook of a run, the line in the audit log for pictures. `web/src/picture.tsx`: pictures drawn by the browser.
- Three optional libraries, extra `formats`, in every lock file but that of the oracle.
- Tests: `tests/test_formats.py` (22, new); `web/e2e/takeaway.cjs`.
- Decisions: `docs/SPEC_PHASE4.md` section 16. Phase 4 is built.

Finding one's way in a study (31 December 2026, after 0.2.0; asked by the author: "Improve the UI")

- Looked at first: every page on a laptop of 1366 by 768, in French. A study had up to 14 tabs in one line and half of them were cut off, reports and review included; nothing said what to do after a demonstration was added; words of the engine were shown in English.
- `src/polisight/api/stage.py`: where a run stands and the one step that comes next, with the page that it opens and the role that it waits for. Served with a run and with the list of studies; a decision-maker gets none.
- `web/src/Menu.tsx`: the menu in groups, the next step on every page, the path on the overview. The menu folds under 900 pixels.
- Names in both languages for tables, columns, checks, kinds of findings, reasons and reports. `tests/test_interface.py` reads the closed lists of the engine: a new word without its two labels fails.
- Found on the way and fixed: the list of studies did not count the results of the plan.
- Left for the next pull request: decimal points in French sentences, and what was still in English.
- The pictures of the README were taken again, except `draft.png` and `assistant.png`, which need the real model: the first shows the page before the menu.

What a French reader sees (31 December 2026; asked by the author: "Correct French first")

- An inventory first: the six demonstrations run from the files to the signed report, and every French text with a decimal point (115 kinds of sentence) or English words (120).
- `src/polisight/core/french.py` and `engine_fr.yaml` (about 125 sentences, 87 names of figures, the steps and the counts of the journal). Applied where a text is displayed (routes, reports, workbook), never to the files of a run: they keep one form, which the checks on figures and the texts by question read. The words of a person, a document or the study are shown as they were written ("article 3.2"): a test on an accepted text found that the first version changed them.
- Checked on the six studies, before against after: 1,053 statistics identical, 79 statements identical but for the comma, 4,713 figures of the French reports identical and in the same order.
- `tests/test_french.py` reads the source: a sentence that the engine can write and that has no French fails, also when no demonstration triggers it.
- The five invented demonstrations are written in both languages (their versions go from 1.0.0 to 1.0.1, and 1.1.0 to 1.1.1). The Algerian pack does not change.
- Still in English: the messages of errors that come from the engine, six names of invented sources, the one objective of the Algerian pack, and names of variables (`rural_school`), which belong to the study.
- The wording of `engine_fr.yaml` is a proposal until the author has read it.

## Waiting for the author

0. Read `docs/TEXTS_BY_QUESTION.md` (milestone 16): the scale of certainty and the 34 points by kind of policy, in both languages. They are proposals until the author has read them. Corrections go in the YAML files of `src/polisight/readings/`, or in a list sent back.

0a'''. Decide on Parquet (milestone 22, `docs/SPEC_PHASE4.md` M22-5): the light library cannot read a column of yes and no with empty cells. A heavier one reads everything, for 16 to 30 MB more in the installer. And try a real file of Stata or SPSS.

0a''. Try a review between two real computers, with a colleague and by the means that you would use (milestone 21): `docs/PERSONAL_GUIDE.md`. It was only tried here between two installations on one machine.

0a'. Read the words of "How it works" (milestone 20): `docs/TEXTS_BY_QUESTION.md`, in both languages. They are a closed list, and they are evaluation practice more than software.

0a''''. Read the French of `src/polisight/core/engine_fr.yaml`: one line for each sentence, the English and then the French.

0a. Read the headings and the words of the protocol (milestone 19): plan an invented evaluation (`docs/USER_GUIDE.md`, "Planning an evaluation before the data"), open the document, and say which headings your funders or ministries expect and do not find. Every word is in `src/polisight/planning/wording.py`.

A reading, a trial on Windows, two commands on the real data and two on a model server. None prints anything at unit level.

0b. **Done by the author** on 31 December 2026, with version `0.2.0`: it worked. Not said yet: what Windows showed, what was not clear. The request was: try the Windows installer on a real computer (milestone 17). It is in the artefacts of the last run of the workflow `windows` on GitHub, under the name `PoliSight-windows` (a GitHub account is needed). Follow `docs/PERSONAL_GUIDE.md` with a demonstration, and say what was not clear: what Windows showed before the installation, whether the browser opened, how long the demonstration took. The integration tries the installer without a person: nobody has read its windows yet.

0c. **Done by the author**, same report, with Gemma 4 E4B. Still missing, because section 3 of `docs/SPEC_PHASE3.md` waits for them: its three verdicts on that computer, its memory and the times. The request was: on the same computer, install the model with the assistant (milestone 18): Start menu, "PoliSight - language model". Then say how long the download and the test took, copy the verdicts and the "Details of the test" (counts only), and say how long the texts of a demonstration took: these are the times that section 3 of `docs/SPEC_PHASE3.md` waits for. The workflow `real-gemma` does the same on a machine of GitHub, without a person and without the page.

1. Replication table (milestone 2, still to be pasted back):

It prints a pass/fail table of aggregates and the library versions; counts under five print as `<5` and statistics on such counts as `withheld`; nothing at unit level:

```bash
polisight replicate --pack packs/dz_startup_label --data <directory of the four source files, outside the repository>
```

Expected: the preparation targets of milestone 1, then the k-selection table, stability, segment sizes and profiles, silhouettes, agreement between methods, anomalies by segment, sensitivity band, anomaly profile, second space, cohort composition and topic terms. It judges 223 targets and reports 8 for information. Paste the table back. It takes under a minute.

Differences are reported, not tuned away. Likely sources if some rows fail: library versions (Q13), and the mixture figures (quirk A2).

2. Report and disclosure scan. It prints counts of tables, cells withheld, file hashes and PASS or FAIL. The reports stay on your machine, under `exports/` of the run; do not commit them.

```bash
polisight prepare --pack packs/dz_startup_label --data <data directory> --out <run directory> --vault <vault directory>
```

```bash
polisight analyse --pack packs/dz_startup_label --run <run directory>
```

```bash
polisight report --pack packs/dz_startup_label --run <run directory>
```

Paste back the output of the last command, and say whether the report reads correctly.

3. Evaluation harness on real Gemma (milestone 4). Done on E2B and E4B: `docs/SPEC_PHASE3.md` section 13.1. Neither is enough for drafts on a whole study; useful again with a larger model on a server. No restricted data are involved: the evidence is the public aggregate file. On the machine of the model server, first:

```bash
polisight llm doctor --base-url http://localhost:11434/v1 --model <local gemma tag>
```

then, if it ends with `usable by PoliSight: YES`:

```bash
polisight llm eval --pack packs/dz_startup_label --gold reference/gold/dz_startup_label.gold.yaml --base-url http://localhost:11434/v1 --model <local gemma tag> --out <directory outside the repository>
```

Paste back both outputs. The second prints one table (coverage by family, schema validity, unverifiable figures, causal sentences, repairs, fallbacks) and the library versions; it prints no generated text. The texts are written to `<directory>/eval_texts.md` for reading, next to each gold point. Add `--context-tokens <n>` if the server runs with a window larger than 8,192 tokens (`OLLAMA_CONTEXT_LENGTH`), and `--lang fr` for a French run.

4. Documents and coding on real Gemma (milestone 13). Done here on E2B and E4B: `docs/SPEC_PHASE3.md` section 1.3. Useful again with a larger model. All texts are invented. From a copy of the repository, on the machine of the model server:

```bash
polisight llm eval-texts --base-url http://localhost:11434/v1 --model <local gemma tag> --out <directory outside the repository>
```

Paste back the table. It gives the questions answered with the right passage (12), the absent answers recognised (6), kappa by code and by language on 56 contributions, and what the checks dropped. It makes about 135 short requests. If the server has an embedding model, add `--embedding-model <tag>`. The answers are in `<directory>/eval_texts_tasks.md` for reading.

## Next

The seven milestones of `docs/SPEC.md` section 11 are built. `main` is the default branch and pull requests 1 to 9 are merged into it (merge commits, in order, at the author's request). The README was rewritten in both languages (objectives, features, guarantees, documentation index) with six screenshots of synthetic data in `docs/images/`, regenerated by `web/e2e/screenshots.cjs`; the French README now says "pack d'étude", as the interface and the guides do. What remains is the author's:

- try the installer and the assistant on a real computer, and paste back the replication table and the report on real data ("Waiting for the author"); differences will be reported, not tuned away;
- try the Compose installation on a real server.

`0.1.0` was published by the author on 31 December 2026 as a pre-release (tag `v0.1.0`), and checked as a visitor sees it: files, fingerprint, text, links, and the package used from the first start to a report. The checks above are still to be made; "Not verified yet" in the release notes says so.

`0.2.0` was published by the author on 31 December 2026 as a pre-release (tag `v0.2.0`), with everything of phase 4, and checked as a visitor sees it: files, fingerprints, text, links, and the package used from the first start to a report. The workflow `real-gemma` was not run for it; nothing that it covers had changed. An update from the published `0.1.0` was tried (`tools/smoke_upgrade.py`): two studies, their 18 results, decisions, reports and texts are unchanged, and the old version refuses the updated folder in words. This trial found that the demonstration on places took about seven minutes, in `0.1.0` too: each demonstration now has the size that its study was invented for. A message for evaluators was written, with six questions: their answers decide what comes next.

`0.3.0` is prepared (1 January 2027): the menu and the next step, and the French that a French reader expects. An update was tried from 0.1.0 and from 0.2.0; the database does not change, so 0.2.0 still opens the folder. The two exercises of the message to evaluators were done in French with the installed package, from the first start: two things were changed on the way (the first screen offers a demonstration first, the shortest one; the plan shows its secondary outcomes by name). The author publishes it with `docs/RELEASING.md`, and the message to evaluators then names it.

Phase 2 is specified in `docs/SPEC_PHASE2.md` (approved). Milestones 8 to 14 are built: none is left. Phase 3 (`docs/SPEC_PHASE3.md`): milestones 15 to 18 are built, none is left. A correction followed (section 17): the labels of the figures no longer look like segments, and a figure given to the wrong group is refused. The README was then rewritten in both languages around what PoliSight is now: a toolbox for evaluation, of which the description of beneficiaries is one part.

Phase 4 is specified in `docs/SPEC_PHASE4.md` (approved with its defaults, 31 December 2026): plan an evaluation before the data (milestone 19), evidence along the theory of change (20), a review from another computer (21), Stata, SPSS, `.xls` and Parquet files, tables and charts to take away (22). Milestones 19 to 22 are built: phase 4 is complete. The pause to look at what two or three evaluators said (question P1) has begun with `0.2.0`: what stops them decides what comes next.

The trials behind it found one weakness in the product: the smallest detectable effect of the advisor, for difference in differences and staggered entry, is too optimistic when an outcome moves slowly (share of studies that find it: 0.60 to 0.94 instead of 0.80, `docs/SPEC_PHASE4.md` section 1.2). No result depended on it. Corrected in milestone 19 (section 13.1).

## Open questions

Full list: `docs/SPEC.md` section 13.

- Q1: the header-only templates are empty. The pack requires only the headers known from the scripts; the two application-file fields of B2 are found by pattern.
- Q4: Zenodo DOI for `CITATION.cff`.
- Q9: cohort counts sum to 1,137; the replication table reports the counts found.
- Q13: library versions that produced the published numbers; the replication table prints the ones in use. Versions do matter a little: on synthetic data, numpy 2.5.3 to 2.5.5 with pandas 3.0.5 to 3.1.2 moves the stability of the six-segment solution from 0.885 to 0.891, and no unit changes segment.
