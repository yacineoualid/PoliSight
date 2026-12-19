# PoliSight: project brief

PoliSight is an open-source, on-premise platform for the exploratory evaluation of public policies. The repository, the Python package and the command-line tool are all named `polisight`.

Commit this brief as `docs/PROJECT_BRIEF.md`. It stays the reference for scope in every later session.

## Goal

Build a complete, deployable, on-premise product that lets a public evaluation unit load the administrative records of any support programme and obtain:

1. a documented, privacy-preserving preparation of the data;
2. the structure of the beneficiary population, discovered by unsupervised learning: stable segments, concordant anomalies, cohort dynamics, latent themes in free text;
3. findings that have passed an explicit validation loop, including review by domain experts;
4. written insights, implications and recommendations drafted by a locally hosted LLM (Gemma family) and grounded in those findings.

No data leaves the organisation's network at any point.

The product turns the method of a doctoral thesis into software: "Using unsupervised learning for the evaluation of public policies: the case of start-up support measures in Algeria". The thesis showed that this method, run on existing administrative data on an ordinary workstation, reveals what aggregate reporting hides: five beneficiary profiles, unequal exposure to the instruments, a core of intensive users, high-growth trajectories buried in the average, and a shift of projects towards AI that the official nomenclature does not see. PoliSight must make that repeatable for other policies and other administrations.

Be ambitious on scope: this is a product with a UI, roles, an audit trail, reports and packaging, not a notebook.

## Where you are working

You work on the `polisight` GitHub repository in a cloud session. Every session starts from a fresh clone, so the repository is the only memory between sessions: anything a later session needs must be committed.

- One branch and one pull request per milestone. I review and merge. Tags and releases are mine to create.
- At the end of every session, update `docs/PROGRESS.md`: what is done, what comes next, open questions.
- Your environment has no GPU, no access to model registries by default, and never holds real data. Where a check needs a real Gemma model or the restricted data, give me one command to run on my machine. It must print an aggregate result that I can paste back to you.

## Reference material (attached to this conversation)

The files below are attached to this conversation. They are not yet in the repository. Most are in French; write code, comments and documentation in English.

1. Replication package (zip): the thesis code (`code/`), processing documentation (`docs/`), aggregate results (`aggregate_outputs/`), figures and README. This is the ground truth for algorithms and parameters.
2. Thesis manuscript. Chapter 4 is the protocol, chapter 5 the data pipeline and the data-protection rules, chapter 6 the results, chapter 7 and the general conclusion the implications, limits and recommendations.
3. English article that condenses the method and the results.
4. Figures and tables that encode the logic: overall process (Fig. 4.1), analytic pipeline (Fig. 4.2), validation loop (Fig. 4.3), grid of tasks, tools, safeguards and deliverables (Fig. 4.5), privacy risks and measures (Table 5.4), results set against aggregate statistics (Table 6.4), findings to implications (Table 7.1), limits with their incidence and mitigation (Table 7.3), three-horizon roadmap (Fig. 7.1).
5. Header-only templates of the four source files, with no data rows.

Start by checking what you received against this list. If the replication package or the thesis is missing, or you cannot read or save one of them, stop and tell me. For anything else that is missing, say so and continue.

What goes into the repository:

- Commit the replication package under `reference/replication_package/` and the templates under `reference/schemas/`. The package is already public (code under MIT, documentation under CC BY 4.0).
- Do not commit the thesis manuscript, the article or the figure files. They are unpublished and the repository is public. Write `docs/METHOD.md` instead: a self-contained English restatement of the method, complete enough that a later session that has never seen the thesis can implement and justify every design choice. It covers the protocol and its parameters with their rationale, the five principles, the validation loop, the data-protection rules, and the formats of findings, implications, recommendations and limits, using Tables 6.4, 7.1 and 7.3 and Fig. 7.1 as worked examples, with section references to the thesis.
- Extract from chapter 7 and the general conclusion the expected insights and recommendations as a structured gold file for the LLM evaluation harness.

## Data you will and will not see

The beneficiary-level data behind the thesis are restricted. They are not attached, they are not in the repository, and they never will be. Do not ask for them, and do not design any step that needs you to read them.

- Develop and test against synthetic data that you generate (see Verification).
- Real data are processed only by me, on my machine, from a directory outside the repository that is passed as a path argument.
- Any command meant to run on real data prints aggregate results only (counts, indices, pass or fail), never rows, names or free text.
- The only data files that may ever be committed are synthetic data and the public aggregate outputs. Add an ignore file and a CI check that reject data files outside the directories reserved for those two.

## The method is the specification

Port the thesis protocol faithfully before improving anything. The defaults are the parameters in `reference/replication_package/code/`; their rationale is in thesis sections 4.2 to 4.4 and in chapter 6.

Five principles govern every module. Treat them as product requirements:

1. Transparency: every transformation and parameter is recorded. Preprocessing journal, quality audit, variable dictionary, versioned mapping tables, and a run registry (data hash, configuration, code version, seed).
2. Triangulation: no finding rests on one algorithm or one index.
3. Robustness: stability under resampling and sensitivity to parameters are computed for every structure. Unstable structures are not reported.
4. Interpretability: a structure is kept only if it can be described on the original variables.
5. Inferential prudence: outputs describe structure, exposure and composition. They are never presented as causal effects.

Pipeline stages, in the order of the thesis:

- Data preparation: source audit, restructuring, cleaning against closed reference lists, harmonisation through versioned mapping tables, consistency checks, multi-source record linkage (exact key first, normalised name second, residual cases to a manual review queue), feature engineering, whitelist minimisation and pseudonymisation, robust scaling and encoding, missing values handled as "neutral value plus availability indicator", ambiguous zeros never imputed. Two nested analysis spaces: the full population, and the sub-population that has outcome data. Report how the second differs from the first, because being documented is itself socially structured.
- Segmentation: choice of k by elbow, silhouette and, as the deciding criterion, bootstrap stability; triangulation of k-means, Ward and Gaussian mixtures with the adjusted Rand index; robustness on principal components; profiles on the original variables; membership probabilities to flag borderline units.
- Anomaly detection inside each segment: DBSCAN with a per-segment radius read from the k-distance curve, Isolation Forest, and LOF. A unit is retained only if at least two of the three agree. Report the contamination sensitivity band. When one detector flags an implausible share of a segment, report it as an artefact, as the thesis did for DBSCAN on its most dispersed segment.
- Dynamics: segment composition by entry cohort, stock versus flow, renewal as a survival signal.
- Text: topic model on free-text fields, topic shares by cohort, comparison with the official nomenclature. Detect language first; the thesis found one topic that was simply "descriptions written in English".
- Projection (PCA, UMAP) for inspection and communication only. No conclusion rests on it.
- Validation loop with four filters: statistical validity, robustness, interpretability, expert review. A result becomes a finding only after all four. Failing a filter sends the analyst back to the parameters or the variables.

Each finding is tagged with the evaluation function it serves: allocation, steering, vigilance, accountability. The decision-maker view is organised by these four functions.

## From one case to any policy

Everything specific to the Algerian case in the scripts (file and sheet names, column names, the sector, region and legal-form dictionaries, the eight-year eligibility rule, segment names) moves into a declarative study pack: a configuration file plus mapping tables. The engine knows only roles:

- the unit of analysis and its keys across sources;
- direct identifiers (dropped at ingestion) and quasi-identifiers (aggregated before any output);
- variable blocks: A profile, B instruments received, C outcomes and trajectory, D data availability;
- cohort variable, equity dimensions (for example gender and territory), free-text fields;
- reference lists, mapping tables, validity bounds.

Ship two study packs: the Algerian start-up scheme, and a second, deliberately different policy with individuals or households as units (a training or cash-transfer programme, for example). Adding the second must require no change to the engine.

Keep the thesis approach to mixed data (robust scaling plus one-hot encoding) as the default and make the representation pluggable; Gower distance or k-prototypes can come later. Target 10³ to 10⁵ units on a workstation, CPU only. Where a method is quadratic (Ward, silhouette, LOF), subsample in a documented way and record it in the journal.

## Data protection is built into the processing

Follow thesis section 5.5, which applies Algerian Law 18-07. Keep the rules configurable for other jurisdictions.

- Minimise by whitelist at ingestion. Direct identifiers are never persisted in the analysis store.
- Pseudonymise with random study identifiers. The correspondence table is encrypted and stored apart from the analysis data. The thesis script derives identifiers from the seeded generator; keep that only in replication mode.
- Apply a minimum cell size of five (configurable upwards) to every table, chart, export and LLM input, and aggregate small categories.
- Report anomalies as aggregate profiles and as attention points for expert review. Never label a unit as fraudulent or as a failure.
- Segments are steering lenses. Never present them as administrative categories or as a basis for rights: the overall structure is robust, the assignment of a single unit is not.
- Any targeting suggestion states its incidence on the equity dimensions.
- Strip URLs, e-mail addresses and phone numbers from free text before modelling.
- Roles (analyst, expert reviewer, decision-maker, administrator) and an audit log of every access, run, validation and export.

## Local LLM layer

Purpose: turn validated findings into text a decision-maker can use, without sending anything outside.

- Runtime: a model server on the same machine or on the local network. Default to Ollama serving a Gemma model (Gemma 4 at the time of writing) through its OpenAI-compatible endpoint. Base URL and model tag are configuration, and llama.cpp or vLLM must work by changing them. Check the current Ollama and Gemma documentation for model tags, context sizes and structured-output support instead of relying on memory.
- No egress, enforced in code: the application refuses any LLM, embedding or HTTP target outside an allowlist of loopback and private addresses, and refuses model tags that route to a hosted service (Ollama cloud tags, for instance). No telemetry, no model downloads at runtime, no CDN assets in the front end.
- Model weights are never bundled with PoliSight. Document how an administrator obtains them and loads them on a machine with no internet access.
- Input: the LLM receives evidence packs, meaning validated findings with their statistics, sample sizes, robustness measures and limits, plus the policy context entered by the evaluator (objectives, instruments, actors). It does not receive unit-level rows.
- Tasks:
  - propose names and an economic reading for segments;
  - narrate anomaly profiles, cohort dynamics and topics;
  - contrast what aggregate statistics show with what the structure reveals (model: Table 6.4);
  - derive implications and recommendations (models: Table 7.1 and Fig. 7.1);
  - draft the limits register (model: Table 7.3);
  - formulate the questions to put to experts when the data cannot decide between two readings (the thesis does this for the intensive-user core: coherent targeting, or concentration on a small circle?);
  - answer questions about a study, grounded in its findings;
  - during study set-up, suggest column roles and mapping tables from headers and value summaries, for a human to confirm.
- Recommendation format, taken from the thesis: horizon (quick win with existing data, adjustment of instruments, infrastructure), responsible actor, the findings it rests on, cost and legal feasibility, dependencies, robustness of the underlying finding, incidence on the equity dimensions, and its status as an informed orientation, not a prescription.
- Guardrails: structured output validated against a schema; every figure in generated text checked against the evidence pack; a linter for causal wording in French, English and Arabic; every claim cites at least one finding; low temperature; versioned prompts; all inputs and outputs logged. LLM text is a draft until a human reviewer accepts it. If the model server is down, reports are still produced from deterministic templates.
- Testing: in your environment and in CI, test this layer against a stub server that implements the same OpenAI-compatible API with recorded responses. Provide a command that I run against a real Gemma model on my machine.
- Evaluation harness: build an evidence pack from `reference/replication_package/aggregate_outputs/` and score the generated insights and recommendations against the gold file: coverage of the expected points, no unverifiable figures, no causal claims.

## What "impact" means here

The method does not estimate causal impact, and PoliSight must not suggest that it does, in the interface, the reports or the README. Add a separate, clearly labelled module, last in the roadmap, that prepares counterfactual evaluation as the thesis proposes: a comparison pool (rejected or pending applications, for example), stratification by segment, the cohort calendar and, only when post-treatment outcomes and a comparison group exist, matched or difference-in-differences estimates with their assumptions stated. Its outputs never mix with the exploratory findings.

## Product surface

A web application served locally, in French and English, with a layout that can take Arabic (right to left) later.

- Study set-up: describe the policy, upload sources, map columns to roles, define reference lists and linkage keys.
- Data quality: audit checkpoints, journal, linkage rates, manual review queue for unmatched records.
- Structure, atypical cases, dynamics, text: one view each, showing the diagnostics next to the results (choice of k, agreement between methods, sensitivity bands).
- Findings board: every finding with the status of its four filters.
- Expert review workspace: rename, comment, accept or reject segments, anomaly profiles and topics, with the sign-off recorded.
- Insights and recommendations: LLM drafts linked to their evidence, editable, arranged on the three horizons.
- Reports: Word, PDF and HTML export with an automatic methods annex (parameters, validation results, limits).
- Re-run on an updated registry and compare with the previous run: segment stability, cohort changes, renewal rates.
- A command-line interface, `polisight`, that runs a study pack end to end without the UI.

## Open-source project

The repository is public. Set it up so that a stranger can understand it, try it and contribute.

- Licence: MIT for code and CC BY 4.0 for documentation, matching the replication package, unless I tell you otherwise. Use only dependencies with compatible open-source licences and keep a record of them.
- README in English, with a French version, that states what PoliSight does and what it does not do, and gives a five-minute demonstration on synthetic data.
- `CONTRIBUTING.md`, a code of conduct, `SECURITY.md` (how to report a vulnerability, and the threat model for an on-premise deployment), `CITATION.cff` citing the thesis and its Zenodo record, a changelog, issue and pull-request templates.
- GitHub Actions on every pull request: tests, lint, type checks, and the determinism, no-egress, disclosure and data-file checks from this brief.
- No secrets, credentials or personal data in the repository or its history.

## Technical defaults

Challenge any of these in the spec if you have a concrete reason.

- Python 3.11 or later with the thesis libraries (pandas, NumPy, scikit-learn, SciPy, umap-learn), versions pinned.
- Analytics as a pure library with no web dependencies; FastAPI on top; SQLAlchemy with SQLite for a single machine and PostgreSQL for a server; a simple database-backed job queue.
- React and TypeScript front end, all assets bundled locally.
- Packaging: Docker Compose for a server, an offline installation bundle, and a single-machine mode for demonstrations.

## Verification

Give me evidence, not statements: the command you ran and its output.

Checks you run yourself and that CI repeats:

- Synthetic data: write a generator for the Algerian study pack that reproduces the structure and the defects of the real files (ghost columns, multi-level headers, coded values, shifted columns, duplicates, partial linkage) and the published marginals, with planted segments and anomalies. All automated tests use it.
- Determinism: the same configuration and seed give identical outputs.
- No egress: the full pipeline, including LLM calls to the stub, passes with outbound network blocked except the configured local endpoints.
- Disclosure: no exported table and no LLM input contains a cell below the threshold.
- Guardrails: tests show the numeric check catching an invented figure and the linter catching a causal sentence.
- Generality: the second study pack runs end to end with no engine change.
- Packaging: the Docker Compose stack starts and serves the demonstration study.

Checks I run on my machine, each through one command that prints a pass or fail table:

- Replication on real data. Published values:
  - analysis matrices of 1,138 × 33 and 226 × 35;
  - the k-selection table in `ch6_selection_k.csv`;
  - bootstrap stability at k = 5 of 0.991 ± 0.004 (30 resamples of 80 %), against 0.970, 0.965 and 0.923 for k = 3, 4 and 6;
  - segment sizes of 317, 257, 188, 236 and 140;
  - adjusted Rand index of 0.544 between k-means and Ward, with 899 units on the matched diagonal, and of 0.998 between the full space and the 10-component PCA space;
  - the per-segment anomaly table in `ch6_anomalies_par_segment.csv` (49 concordant anomalies), and 33 to 80 across the sensitivity band;
  - 7 concordant anomalies in the second space;
  - a 7-topic model on 1,136 documents and 783 terms;
  - the cohort table in `cohort_composition_by_segment_pct.csv`.
- LLM evaluation against a real Gemma model.

Reproduce the scripts' behaviour first, then refactor. Where a script does something surprising, keep the behaviour in replication mode and list it in the spec. One example: in `matrices()` the first assignment of the space-1 matrix is overwritten by the next line, and the published 33 columns depend on that. If current library versions give different numbers, report the difference; do not tune parameters to match.

## How we work

Session 1, which is the only session that sees the attachments:

1. Check the attachments and commit the replication package and the templates.
2. Write `docs/METHOD.md` and the gold file.
3. Write `docs/SPEC.md`: a traceability matrix (thesis section, requirement, module, test); the study-pack schema, and the finding and evidence-pack schemas; the architecture; the quirks and ambiguities you found in the scripts; open questions for me.
4. Create a short `CLAUDE.md` holding only the commands that run the checks and the rules of this brief that must hold in every session, and start `docs/PROGRESS.md`.
5. Open a pull request and stop for my review. No product code before I approve the spec.

Then one milestone at a time, each ending with passing checks, a pull request and a short note of what changed:

1. Engine core: study packs, synthetic generator, data preparation with journal, audit and dictionary.
2. Analysis: segmentation, anomalies, dynamics, text, projection, validation filters, findings store, replication command.
3. Disclosure control and deterministic reports.
4. Local LLM layer with guardrails and evaluation harness.
5. Web application and expert review workspace.
6. Packaging, administration and user documentation, second study pack.
7. Counterfactual-readiness module.
