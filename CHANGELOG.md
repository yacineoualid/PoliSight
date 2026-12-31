# Changelog

All notable changes to PoliSight are listed here. The format follows Keep a
Changelog; versions follow semantic versioning.

## Unreleased

## 0.3.0 (2027-01-01)

`docs/RELEASE_NOTES.md` says in one page what is new and what is not verified yet. The database does not change:
version 0.2.0 still opens a folder that this one has used.

### Finding one's way in a study

- Changed: the pages of a study are in a menu on the left, in the order of the work: *Prepare*, *Results*, *Conclude*.
  They were tabs in one line, and on a laptop half of them were cut off, reports and review included.
- Added: *Next step*, on every page of a study and in the list of studies: lock the plan, review, sign off, read the
  reports. If it is for somebody else, their role is named.
- Added: the overview says where the study stands, what it asks and how far each answer is. Boxes with nothing to say
  are no longer shown, and the technical record is folded.
- Changed: a demonstration is named after its policy, in the language of the page.
- Changed: tables, columns, checks, kinds of findings and reports have names in both languages. They showed words of the
  engine, in English.
- Changed: the secondary outcomes of a plan are shown by their name, and the button that locks it stays in sight. The
  menu folds on a narrow screen.
- Changed: the first screen offers a demonstration before anything else, and the shortest study first.
- Fixed: the list of studies did not count the results of the plan.

### What a French reader sees

- Fixed: figures take a comma in French, in the findings, the reports, their tables and their drawings ("1,713"). They
  had a point.
- Changed: the details of the checks, the names of the figures, the questions to the expert, the limits of a finding,
  the journal of preparation and the comparison of two runs are in French. They were in English.
- Added: the French of every text of the five invented demonstrations. Their currency is called "florins" in both
  languages.
- Changed: the description of a file in a study pack can be given in each language.
- The files of a run do not change, only what is displayed: the pages of a study already made are in French too. A
  report already written stays as it is.
- What a person, a document or the study wrote is shown as it was written: "article 3.2" is not a figure.
- Changed: `tools/smoke_upgrade.py` expects the old version to refuse the folder only when the database changed.

## 0.2.0 (2026-12-31)

`docs/RELEASE_NOTES.md` says in one page what is new and what is not verified yet.

### Before this version

- Fixed: the demonstration on places invented 1,000 districts, and its synthetic control took about seven minutes. Each
  demonstration now has the size that its study was invented for.
- Added: `tools/smoke_upgrade.py` tries an update as a person lives it: a study made with the published version is
  opened with the new one, unchanged.

### The tools that evaluators already use (milestone 22)

- Added: files of Stata (`.dta`), SPSS (`.sav`), Excel 97 (`.xls`) and Parquet, in the browser and from a study pack.
  Labels replace codes, the values that a file declares as missing are counted, and periods are written as periods.
- Added: tables as Excel or CSV, and all the results and tables of a run in one workbook, whose first sheet says what
  they are worth. A text is never a formula.
- Added: charts as PNG or SVG, with their source and their state inside the image. That of an effect carries its design
  and its interval.
- Added: three optional libraries (`pip install .[formats]`), which the installer and the container hold.
- Changed: a workbook that is damaged is refused in words.

### A review from another computer (milestone 21)

- Added: on a personal computer, a colleague can review from their own PoliSight. A file of released results goes to
  them, a signed answer comes back, and the decisions are recorded after a yes. PoliSight writes and reads these files,
  and never sends them.
- Added: the file is a closed list of parts, without data nor names of files and columns. It is scanned for small cells
  when it is written and when it is opened.
- Added: a received study opens by its declarations alone. Nothing can be run on it.
- Added: the report says "Reviewed by", the name, and "from another computer". An answer signed by the analyst's own
  installation keeps the mention of the same person, whatever its name.
- Changed: the database goes to version 5 (studies received, keys of colleagues). It is done at the first start.

### Evidence along the theory of change (milestone 20)

- Added: an analyst places an accepted result on a link of the theory of change, or on a factor outside the policy, and
  says why; a reviewer accepts or rejects it. Each link has a state from a closed list, and no score. Evidence falls
  with its result. The effect of the whole policy cannot be used as proof of one of its steps.
- Added: a type of question, "how it works", and its text, written by rules only. It is never surer than "with
  reservations".
- Added: the drawing with a sign and dashes for each state, in the application and in the report, and what the study
  holds on each step.
- Added: factors outside the policy can be declared in the browser. Editing the theory there no longer drops them.
- Changed: two of the shipped packs ask how the policy works.

### Planning before the data (milestone 19)

- Added: an evaluation can be planned before there are any data. What is expected is declared, up to four versions are
  compared, and the design advisor judges them with the same table of rules. Marked for each remedy: whether it can
  still be obtained before the policy starts.
- Added: the smallest effect that a study could detect and the size needed for the one that matters, from figures that
  the evaluator enters with their sources. None is proposed.
- Added: the data to ask for, with the question that fails without each record.
- Added: a protocol in English and French (HTML, Word, PDF where available), sealed with a hash, an author and a time;
  amendments name their parent and give a reason. A run keeps the protocol of its study; the application and the
  report say what changed since. The analysis plan starts from the analyses of the protocol and still has to be locked.
- Fixed: the smallest detectable effect of difference in differences and staggered entry takes account of an outcome
  that drifts, and of the weights of the estimator. It was too optimistic when an outcome moves slowly (60 % of simulated
  studies found it, for 80 % announced), and too cautious when units differ for good. With one record before the start,
  it is now an upper bound.
- Changed: the compliance with a threshold can be declared in the browser.
- Database: version 4 (sealed protocols, which can only be added to).

## 0.1.0 (2026-12-24)

First public version. `docs/RELEASE_NOTES.md` says in one page what it does and what is not
verified yet. Below, how it was built, the latest part first.

### A figure and its group

- Fixed: the labels of the figures shown to a model looked like the names of the segments, and a light model gave
  figures to the wrong segment. The labels have changed.
- A sentence that gives a figure to a group that is not its own is refused, in every text that a model writes.
- With the model of a personal computer, drafts on a whole study are no longer offered: the texts by question are.
- Fixed: this check refused some right sentences, when a figure was followed by another thought on another group.
- The evidence says what a segment is: a light model took "S3" for "Stage 3".
- Fixed: two sentences in French held English words.

### Milestone 18: a local language model without a command line

- An assistant, `polisight setup`, in the Start menu and on the page "This computer": it says what the computer can
  run, what it would download, from where and under which licence, then does it after a yes. A download can be
  stopped and resumed. Every file is checked.
- The engine and Gemma 4 for a computer without internet access: a folder prepared elsewhere, on a USB key.
- PoliSight runs the engine itself, for itself: on this computer only, with its online models off, which its log
  has to confirm.
- `polisight llm test`: a short test on invented texts, with a verdict for each use. A use that fails is not
  offered; "read closely" is written next to the drafts.
- Smaller: 44 MB for the engine instead of 1.8 GB, and Gemma 4 without the part that reads images.
- The application still downloads nothing. The rule and its test say what the assistant may do.
- No new library, no change of the database.

### Milestone 17: PoliSight on one computer

- `polisight personal`: PoliSight for one person, on their own computer. It listens on this computer only, keeps
  everything in the user's profile, and is stopped from the application.
- One account that analyses and reviews, there only. Each report and the page of the study say "Analysis and
  review by the same person". A colleague can review with an account of their own.
- An installer for Windows, without administrator rights: private Python, locked libraries, interface, packs. It
  is built by the workflow `windows`, then installed, used from the first start to a report, and removed.
- The package holds the interface and the study packs: it can be installed with `pipx` on a Mac or on Linux.
- `docs/PERSONAL_GUIDE.md`, in English and French, and a section for the IT department.
- `polisight demo` finds the study packs from any folder.
- No new library, no change of the database.

### Milestone 16: texts by evaluation question

- Each evaluation question has a short text, with or without a model: answer in brief, what was
  observed, how sure we are, what cannot be concluded, what to look at next. Five templates, by
  type of question; points to consider, by kind of policy; both in English and French.
- A local model may word three of the five sections, one short request by question. A reviewer
  accepts, edits or rejects each one. Accepted texts are in the application and in the reports.
- PoliSight writes the method and the interval after each sentence. The rule on causal wording is
  judged on the sentence as displayed.
- Points to consider can be ticked and commented, and put in the report on request. A point can be
  turned into a recommendation.
- `polisight llm readings`. Section `readings` of a study pack. `docs/TEXTS_BY_QUESTION.md`.
- Fixed: after the review, reports still said that expert review had not taken place.
- No new dependency, no change of the database.

### Milestone 15: a language layer that works with a real Gemma

- Fixed: with Gemma 4, large requests gave no text. The model is asked not to think before it answers,
  and requests are counted at their real size.
- An answer that is cut is asked again in two halves. Good texts are kept when a repair fails.
- The answer format lists the identifiers that may be cited.
- Fixed: correct sentences refused for "the" in place of "a", "cut-off", "au moins" and a few others.
- `polisight llm doctor` sends a request of real size, and fails when the window of the server is too
  small or when the model thinks all the same.
- Work on the model shows its progress and the time left, and can be stopped.
- `docs/SPEC_PHASE3.md`: phase 3. No new dependency.

### Milestone 14b: work in the browser

- A study can be created without writing a file: policy, files, columns, questions, check on the
  data. The result is a study pack under the home of the instance.
- Uploads: stored as sent, 200 MB at most, readable by the service account only, listed and deleted
  by administrators, refused with `serve --no-upload`.
- Views *Analysis plan* (edit, check, lock, amend in another run), *Documents*, *Contributions* and
  *Unmatched names*. Decisions on unmatched names apply to the next run.
- Language task `column_roles`: the model proposes roles from headers, types and counts. An
  embedding model can be set in the administration.
- Packs: a source declares its separator, decimal mark and encoding.
- Fixed: `polisight qual read` is refused while a person is coding the sample.
- Database schema version 3. No new dependency.

### Milestone 14a: reports by question, recommendations, plug-ins

- For a study with evaluation questions, reports follow the questions: answers in brief,
  policy and theory of change, evaluation matrix, results and what cannot be concluded,
  questions without an answer. A study without questions keeps its report.
- `exports/evaluation_matrix.csv`.
- Web: tabs *Questions* and *Policy*; a decision-maker opens a study on its questions.
- Follow-up of recommendations: owner, due date, status, append-only history, export. The
  database moves to schema version 2 when it is opened.
- `docs/PLUGINS.md` and an example plug-in, `examples/plugin_method/`. The advisor gives a verdict
  on the methods of plug-ins, and a design does not run where its author excludes it.
- No new dependency.

### Milestone 13: evidence library and qualitative material

- `polisight library`: documents (PDF, Word, HTML, text) read into passages, searched by
  words and by meaning, and questioned. An answer quotes the documents word for word or is
  "Not found in the documents". Kept answers become findings (`library.documents`).
- `polisight qual`: contributions without contact details, a codebook that a person
  approves, coding by the local model with that closed list, agreement with a person's
  coding of a random sample, themes (`qualitative.themes`).
- The model client asks for embeddings through the same guard; `polisight llm doctor` checks
  them; `polisight llm eval-texts` scores a model on both tasks, on invented texts.
- Reports and interface show both kinds of finding.
- The evaluation matrix says when a question can be answered without a locked plan.
- The pack `school_meals_rollout` has a consultation in two languages and an example
  codebook.
- **Corrected:** a reviewer's decision applies only to the text that was reviewed. When a
  method runs again and gives its number to another result, that result is a candidate.
- One new dependency: `pypdf`, optional.

### Milestone 12: rule changes and value for money

- Eligibility rules and amounts as data, read by a small interpreter.
- `simulation.rule_change` (`polisight simulate`): who would enter and leave under
  another rule, their composition by group and the cost. Static, and said to be.
- `economics.cost_effectiveness` and `economics.cost_benefit` (`polisight cost`): costs in
  constant prices, discounted, set against an accepted effect. An entered effect gives a
  scenario, labelled as such, that supports no recommendation.
- `polisight review`: list the released findings and record a decision from the command
  line.
- Web: an analysis that needs an accepted effect waits, and runs after the review.
- Surveys are prepared, with weights, strata and clusters.
- The packs `study_grant_threshold` and `school_meals_rollout` propose these analyses.
- **Corrected:** the advisor checks that a dataset holds the variables of a rule, and sees
  the effects that a reviewer has accepted.
- No new dependency.

### Milestone 11: designs on places and series

- `impact.synthetic_control` and `impact.its`: synthetic control, with placebo inference
  over the untreated places, and interrupted time series, with or without a comparison
  series. `impact.did` and `impact.staggered` accept panels of places.
- When fewer than five places or clusters are treated, the treated ones are drawn again
  to obtain the interval.
- Charts of observed against comparison or projection, in the reports and the interface.
- The advisor gives the smallest detectable effect of both designs, from data before the
  start only.
- The pack `clean_air_regulation` proposes three designs, from plan to report.
- **Corrected:** the advisor judged a question on datasets that do not hold its outcome;
  the test of earlier trends rejected sound studies too often when very few clusters are
  treated; the interface showed a check that does not apply as not satisfied.
- No new run-time dependency; `pysyncon` joins the packages of the reference job.

### Milestone 10b: comparisons over time and around a threshold

- `impact.did`, `impact.staggered` and `impact.rd`: difference in differences with
  estimates by period, staggered entry, regression discontinuity (full or partial
  take-up; a score with few values is compared in a window). Under a locked plan, with
  diagnostics that can make a result not credible.
- Wild cluster bootstrap when few clusters are observed.
- Charts of these designs in the reports and in the interface.
- **Removed:** the package `polisight.counterfactual`, its tab and its route. What is
  ready for an evaluation is now part of `polisight advise` and of the design advisor;
  `polisight counterfactual` says so and exits with code 2.
- **Corrected:** the advisor's smallest detectable effect of a regression discontinuity
  was about half of what the design can detect.
- Reports, the web application and `polisight demo --pack` accept studies without a
  register of beneficiaries.
- The packs `study_grant_threshold`, `school_meals_rollout` and `training_jobseekers`
  propose these designs.
- The estimators are compared with published packages in a CI job of their own
  (`requirements-oracle.lock`). No new run-time dependency.

### Milestone 10a: first impact designs and the review of effects

- Effects are reported, as impact findings only: randomised experiment, matching
  and weighting (`polisight run --method impact.experiment | impact.matching`),
  under a locked plan. The rules of `CLAUDE.md` and section 2 of `docs/SPEC.md`
  change accordingly.
- Results that fail a decisive diagnostic are shown as not credible and cannot be
  accepted, cited in a recommendation or sent to the language model.
- Reviewer's checklist for effects; a study can require several signatures.
- Section on effects in the reports, with deviations from the plan.
- Generated text may state an effect only in a claim that cites a validated impact
  finding and names its design and its interval.
- Web: the analyst locks and runs the plan proposed by the pack; effects are drawn
  with their interval and diagnostics.
- `polisight plan draft`. Sixth study pack, `reminder_letter_trial` (fictional).
  The pack `training_jobseekers` moves to schema version 2.
- New dependency: statsmodels (BSD-3-Clause).

### Milestone 9: design advisor

- `polisight advise`: every evaluation design judged feasible, feasible on
  conditions or not feasible from the declared policy and counted data, with
  the reason, the data that would change it, and the questions that cannot be
  answered. A decision table of 65 rows, in English and French.
- Smallest detectable effect per feasible design.
- A "Design advisor" tab for analysts and reviewers.
- Two optional language tasks: proposals for the intake from a pasted policy
  text, and a plain-language explanation that cannot change a verdict.
- Unit panels are prepared with pseudonymised identifiers.
- Two more fictional study packs: `study_grant_threshold`,
  `school_meals_rollout`.

### Milestone 8: foundations of phase 2

- Pack schema version 2: policy intake, declared datasets (eight shapes, roles,
  disclosure status), evaluation framework (theory of change, questions,
  indicators). Version 1 packs load unchanged; `polisight pack upgrade` writes
  the version 2 file.
- A study may have no unit registry: place panels and time series are prepared
  and checked against their declared shape. Aggregate inputs are public
  (cited) or derived (rows under the minimum cell dropped).
- Method registry with plug-in discovery; the exploratory analysis is the
  first registered method, with identical outputs. `polisight methods list`,
  `polisight run --method`.
- Findings: families, impact block (estimand, design, assumptions,
  diagnostics, interval), status "not credible".
- Analysis plan locked with a hash and a time; impact methods refuse to run
  without it; work outside the plan is recorded as a deviation.
  `polisight plan lock | show | diff`, `polisight intake check`.
- Evaluation matrix per run, with the questions that cannot be answered.
- Third study pack, `clean_air_regulation` (fictional), with its generator.

### Phase 2

- `docs/PROJECT_BRIEF_2.md` and `docs/SPEC_PHASE2.md`.

### Documentation

- README rewritten in both languages around the evaluation of a policy: what can be asked, how a
  study flows, the six cases shipped, and what is not verified yet.
- French versions of the administrator and user guides.
- README rewritten in English and French: objectives, features, guarantees
  and their tests, documentation index, screenshots of synthetic data.

### Milestone 7: counterfactual-readiness module

- `polisight counterfactual` and a separate tab: what an impact evaluation
  needs and what the study has (stratification by segment, cohort calendar,
  comparison pool, outcomes).
- When a pack declares a comparison pool and an outcome after entry: matched
  comparison and difference in differences, each with its stated assumptions,
  a balance table and figures by segment.
- Outputs are written apart, labelled, and never enter findings, exports,
  reports or the input of a language model.
- The second study pack declares a waiting list and an employment outcome;
  its synthetic generator plants a known gain.

### Milestone 6: packaging and a second study pack

- Second study pack, `training_jobseekers` (individuals, CSV sources, English
  text), with its synthetic generator. It runs with the same engine.
- Reports are written again after the expert review, from the reviewed
  findings and the accepted texts; decision-makers can download them.
- `polisight demo`: a single-machine demonstration on synthetic data.
- Container image, Compose file with PostgreSQL, offline bundle builder,
  smoke test, runtime lock file.
- The database records its schema version; a database written by a newer
  version is refused.
- The built interface ships inside the wheel and the image.
- Administrator and user guides, French README, contributing guide, code of
  conduct, issue and pull request templates, licence check of dependencies.
- Fixed: anomaly detection stopped on a segment smaller than its neighbourhood
  size; such a segment is now reported as not examined. A finding about
  several languages was raised for single-language text.

### Milestone 5: web application

- Server (FastAPI), database (SQLite or PostgreSQL), job queue, roles,
  expert review with sign-off, run comparison, append-only audit log.
- Interface in English and French, with its own charts and no foreign address.

### Milestone 4: local language-model layer

- Egress guard, stub server, prompts, guardrails on generated text, review of
  drafts, evaluation harness against a gold file.

### Milestone 3: disclosure gate and reports

- Minimum cell rule with complementary suppression, exports with a manifest,
  independent scan, reports in English and French (HTML, Word, PDF).

### Milestone 2: analysis

- Segmentation with stability and triangulation, atypical cases, cohorts,
  topics, findings with four validation filters.

### Milestone 1: engine core

- Study packs, data preparation with journal, linkage, vault and
  pseudonymisation, synthetic data, replication mode checked against the
  unchanged thesis scripts.
