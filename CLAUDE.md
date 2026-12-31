# PoliSight

Read `docs/PROGRESS.md` first, then `docs/SPEC.md`. Scope is in `docs/PROJECT_BRIEF.md`, the method in `docs/METHOD.md`. Phase 2 (milestones 8 to 14): `docs/PROJECT_BRIEF_2.md` and `docs/SPEC_PHASE2.md`; the rules below change only in the milestone that the specification names. Phase 3 (milestones 15 to 18): `docs/SPEC_PHASE3.md`, whose section 9 lists the rules that change and when. Phase 4 (milestones 19 to 22): `docs/SPEC_PHASE4.md`, whose section 9 lists the rules that change and when.

## Checks

```bash
python tools/check_data_files.py
ruff check .
mypy
pytest
```

`pytest -m oracle` compares replication mode with the unchanged thesis script; `pytest -m determinism` runs the pipeline twice and compares every artefact, reports included; `pytest -m disclosure` scans every export and every LLM evidence pack for cells under the minimum cell size; `pytest -m guardrails` covers the egress guard, every check applied to generated text, and what real models do that a stand-in did not (thinking, cut answers, requests too large); `pytest -m no_egress` runs the whole pipeline against the stub model server with outbound connections blocked (CI repeats it inside a loopback-only network namespace). `pytest tests/test_web.py` covers the web application (roles and zones, review, audit log). `pytest -m e2e` drives the built interface in a headless browser, in English and French; it is skipped unless the interface is built. `pytest -m generality` runs the second study pack end to end and scans the engine for vocabulary that belongs to a pack; `pytest -m packaging` covers `polisight demo`, the schema version, the Compose file, the open-source files, and that a version number is announced everywhere or nowhere (`docs/RELEASING.md`). `pytest -m migration` checks that version 1 packs load unchanged and that the oracle files and the replication package have the hashes recorded at the start of phase 2; `pytest -m registry` covers method declarations, plug-in discovery and the exploratory analysis run as a registered method (identical artefacts); `pytest -m plan` covers the locked analysis plan: hash, refusal of impact methods without a lock, refusal to serve later outcomes before the lock, deviations. `pytest -m planning` covers an evaluation planned before its data: the advisor on declared facts against the advisor on the shipped packs, each size against simulated studies, the data to ask for, the protocol and its seal, and what changed once the data arrive (`python tools/planning_study.py --reps 2000` for the milestone's table). `pytest -m formats` covers files of Stata, SPSS, Excel 97 and Parquet (the same study in each gives the run of CSV; damaged files; the reader's own process), and the tables, workbook and pictures that are taken away. `pytest -m exchange` covers a review from another computer: the closed content of the file, the scan, the answer, each refusal, who counts as the same person, and what a received study refuses. `pytest -m theory` covers evidence along the theory of change: what may be placed on a link, its states, the closed wording that claims no effect, evidence that falls with its result, reports and roles. `pytest -m advisor` has one test per row of the design advisor's decision table, the verdicts expected on the five shipped packs, the checks on the two language tasks that help with it, and what is ready for an evaluation in a study with a register. `pytest -m recovery` checks that each impact estimator recovers a planted effect and agrees with its reference; `pytest -m coverage` checks its intervals and false positives over 200 simulated datasets (`python tools/coverage_study.py --reps 2000` for the milestone's table); `pytest -m diagnostics` checks that a planted violation makes the result not credible; `pytest -m impact` covers what impact methods refuse, the correction for multiple tests, the reviewer's checklist and signatures, reports and routes. All are part of plain `pytest`.

`pytest tests/test_designs.py` runs difference in differences, staggered entry and regression discontinuity from the locked plan to the report (it carries the markers above); `pytest tests/test_aggregates.py` does the same for synthetic control, interrupted time series and the designs on places. `pytest -m simulation` covers rules as data, the simulation of a rule change and surveys; `pytest -m economics` covers costs, cost-effectiveness and cost-benefit against figures worked out from the raw files, the refusal of effects that are not accepted, and scenarios. `pytest tests/test_library.py` covers documents, passages, search and answers that quote (planted instructions included); `pytest -m qualitative` covers the approval of a codebook, closed codes, agreement with a person, themes, and that no quotation leaves zone A. `pytest tests/test_questions.py` covers the report by evaluation question, the matrix and the theory of change; `pytest tests/test_followup.py` the view by question and the follow-up of recommendations; `pytest tests/test_plugins.py` the example plug-in, from installation to report. `pytest tests/test_builder.py` covers a study declared on screen (stored files, description of columns without values, pack written, dry run); `pytest tests/test_interface.py` the menu of a study, its next step and the labels of the words of the engine in both languages; `pytest tests/test_french.py` what a French reader sees: every sentence that the engine can write has its French, and the figures stay the same; `pytest tests/test_workbench.py` the routes behind the work in the browser (creation, plan editor, documents, coding, unmatched names) and the labels of every closed list in both languages. `tests/test_oracle_impact.py` (`-m oracle_impact`) compares the estimators with published packages, some under the GPL: it is skipped unless `requirements-oracle.lock` is installed, in an environment of its own, and CI runs it in the job `oracle-impact`. Never add those packages to the other lock files.

`pytest -m readings` covers the texts by evaluation question: templates, the scale, what is written in each state of a question, drafts, decisions, reports and routes. After a change under `src/polisight/readings/`, run `python tools/build_readings_doc.py`.

`pytest -m personal` covers PoliSight on one computer: first start with its code, the role that exists there only, the mention "same person" in reports, the address it answers to, the program started and stopped. `python tools/smoke_personal.py --python <python>` tries an installed copy from the first start to a report; the workflow `windows` does it on the installer that it has just built and installed, and runs the tests on Windows. Before a release, `python tools/smoke_upgrade.py --old <python> --new <python>` opens with the new version a study made with the published one (`docs/RELEASING.md`).

`pytest -m setup` covers the assistant of the language model: what it downloads, from which addresses, after which consent, the private engine, the quality test and the uses that it allows. It runs against a local copy of the sites and a stand-in engine (`tests/local_sites.py`, `tests/fake_engine.py`). The workflow `real-gemma` does it with the real ones, on Windows, by hand, before a release, and when `setup/models.yaml`, the engine or the quality test change. A new version of the engine or of a model: `python tools/record_models.py`.

After a change to `requirements.lock`, regenerate `requirements-personal.lock` too (`docs/DEPENDENCIES.md`).

After a change under `web/`: `cd web && npm run build` (type check and bundle), then `pytest -m e2e`.

After a change to `Dockerfile`, `compose.yaml` or a lock file: `python tools/check_licences.py requirements.lock`, and, where Docker is available, `docker compose up -d --build`, load the demonstration (`docs/ADMIN_GUIDE.md` section 2) and run `POLISIGHT_PASSWORD=<demo password> python tools/smoke_test.py --new-run`. CI does this in the `packaging` job.

After a change to the public aggregate files or to `tools/build_gold_evidence.py`, run `python tools/build_gold_evidence.py`.

Install: `pip install --require-hashes -r requirements.lock && pip install --no-deps -e .`, and `npm ci` in `web/` (regenerate the lock with the command in `docs/DEPENDENCIES.md`).

Add each new check here when its milestone introduces it (guardrails, no egress: `docs/SPEC.md` section 10.1).

## Rules that hold in every session

Data
- The restricted beneficiary-level data are never in the repository and never read here. Do not ask for them. Do not design a step that needs them.
- Real data are processed only by the author, on their machine, from a directory outside the repository passed as a path argument.
- A command meant for real data prints aggregate results only (counts, indices, pass or fail). Never rows, names or free text.
- Only synthetic data and the public aggregate outputs may be committed, in the directories that `tools/check_data_files.py` allows.
- Never commit the thesis manuscript, the article or their figure files.
- No secrets, credentials or personal data in the repository or its history.

Product
- No data leaves the organisation's network: no hosted model, no telemetry, no CDN. Model weights are never bundled. A review file holds released results only, and PoliSight never sends it.
- The application never downloads. The setup assistant (`polisight/setup/`), a separate program, may fetch the engine and the model from a closed list of addresses after the user's consent. Nothing of the application imports it.
- Minimum cell size of five on every table, chart, export and LLM input.
- Never label, score or rank a unit, and never call one fraudulent or a failure. Segments are not administrative categories.
- An effect is reported only as an impact finding: produced by a registered impact design, stating its estimand, design, assumptions, diagnostics and uncertainty, and accepted by a reviewer. A descriptive finding is never worded causally.
- A result that fails its diagnostics is kept and shown as not credible. It is never hidden and it cannot support a recommendation or a cost analysis.
- Impact, simulation and cost methods run only under a locked analysis plan. Anything outside the plan is recorded as a deviation or labelled exploratory. A sealed protocol does not replace it.
- A figure worked out before the data is a projection: it states the source of each number entered and never appears among results.
- When the analyst and the reviewer are the same person, every report and the view of the study say so. A review signed by the analyst's own installation counts as the same person. One account may hold both roles on a personal computer only (`polisight personal`), never on a server.
- Feasibility of a design is decided by the advisor's decision table, never by the language model.
- The LLM receives validated aggregate findings, policy documents loaded into the evidence library, and declared qualitative material after contact details are stripped. It never receives administrative rows. Its text is a draft until a reviewer accepts it.
- Evidence on a link of the theory of change is never presented as a measure of effect, and its state is never a score.
- Generated text may use causal wording only in a claim that cites a validated impact finding and names its design and its interval. The design and the interval may be written by PoliSight after the claim; the rule applies to the claim as displayed.
- Nothing case-specific in the engine: it belongs in a study pack.
- Reproduce the thesis scripts first, then refactor. Do not tune parameters to match published numbers; report differences.

Process
- One branch and one pull request per milestone. The author reviews and merges. Tags and releases are the author's.
- Evidence, not statements: give the command and its output.
- Where a check needs real Gemma or the restricted data, give the author one command that prints an aggregate result to paste back.
- Code, comments and documentation in English.
- Update `docs/PROGRESS.md` at the end of every session.
