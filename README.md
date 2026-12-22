# PoliSight

[Français](README.fr.md)

**See who a public programme actually reaches, from the records it already
keeps, without any data leaving the building.**

PoliSight turns the administrative records of a public support programme into
a documented picture of its beneficiaries: who they are, how they group, which
cases are atypical, how entry cohorts change. Every result is a finding that
an expert reviews before a decision-maker sees it. It runs on the
organisation's own machines.

![Overview of a run: units, segments, findings and the limits of the analysis](docs/images/overview.png)

*All screenshots show synthetic data produced by the generators shipped with
the project.*

## Contents

- [Why PoliSight](#why-polisight)
- [What it does not do](#what-it-does-not-do)
- [Features](#features)
- [How a study flows](#how-a-study-flows)
- [See it in two minutes](#see-it-in-two-minutes)
- [Install on a server](#install-on-a-server)
- [The command line, step by step](#the-command-line-step-by-step)
- [Guarantees and the tests behind them](#guarantees-and-the-tests-behind-them)
- [Documentation](#documentation)
- [Status](#status)
- [Contributing](#contributing) and [Licence](#licence)

## Why PoliSight

A young support programme is usually followed by counting: files received,
labels granted, amounts paid. Its effect cannot be measured yet, because
outcomes are not observed, there is no comparison group, and the programme is
still changing. But the registers it fills every day already say a great deal
about who enters, and nobody reads them as a whole.

PoliSight implements the method of a doctoral thesis on unsupervised learning
for public policy evaluation, first applied to the Algerian start-up label
scheme (`docs/METHOD.md`). Its objectives:

- **Describe before judging.** Give the administration a structured picture of
  its beneficiaries (segments, atypical cases, cohorts, themes in free text)
  while an impact evaluation is not yet possible.
- **Make every result accountable.** A result is a *finding* that passes four
  filters: statistical, robustness, interpretability and expert review.
  Nothing reaches a decision-maker without a named reviewer's decision.
- **Keep the data at home.** On-premise, no hosted service, no telemetry, and
  no figure that rests on fewer than five units.
- **Be reusable.** Everything specific to a policy lives in a declarative
  study pack. A new programme needs a new pack and no change to the engine.
- **Prepare the next step.** Say what a later impact evaluation would need,
  and what the study already has.

## What it does not do

- It never presents a description as an effect. An effect is reported only when a
  declared evaluation design produced it, with its assumptions, diagnostics and
  interval, and only a reviewer can validate it.
- It does not score, rank or label individual units. No unit is called a
  fraud or a failure. An atypical case is a case to look at.
- Its segments are not administrative categories and are not meant to become
  eligibility rules.
- It does not need a language model. If one is used, it runs on the
  organisation's network and only ever drafts.

## Features

### Data preparation you can audit

- Reads the registers as they are (Excel, CSV), with the column headers,
  cleaning rules and mapping tables declared in the study pack.
- Links sources to each other and reports the quality of the linkage.
- Replaces direct identifiers with pseudonyms. The correspondence table is
  encrypted and kept in a vault apart from the analysis.
- Writes a journal of every transformation, a quality audit and a variable
  dictionary, so that every figure can be traced back.

### Analysis

- **Segments**: k-means, Ward hierarchical clustering and Gaussian mixtures,
  compared on quality indices and on stability under resampling.
- **Atypical cases**: flagged only when two of three detectors agree.
- **Cohorts**: how the composition of entrants changes over time.
- **Text**: topics in free-text descriptions (in the thesis case, French and
  Arabic).

![Structure tab: segment shares, silhouette and stability](docs/images/structure.png)

![Dynamics tab: composition of entry cohorts over time](docs/images/dynamics.png)

### Findings and expert review

Each result is stored as a finding with its evidence and its four filters. It
stays a candidate until a reviewer names it, accepts it, accepts it with an
amendment or rejects it, and then signs off the run.

![Findings and review: a reviewer decides on each finding](docs/images/review.png)

### What a decision-maker receives

Validated findings and accepted texts, and nothing else, in English or in
French.

![Decision-maker view, in French, after sign-off](docs/images/decision-maker-fr.png)

### Disclosure gate

Everything that leaves the analysis store (tables, charts, exports, reports,
the input of a language model) passes a gate with a minimum cell size of five
and complementary withholding. Exports come with a manifest that gives the
hash of every file.

### Reports

Deterministic reports in English and French, as HTML, Word and PDF: the same
run gives the same files, byte for byte. After sign-off, a reviewed report
holds only what the reviewer accepted.

### Web application

- Four roles, each with its own zone:

  | Role | Access |
  |---|---|
  | administrator | accounts, audit log, model server, uploaded files (names and sizes); no study content |
  | analyst | studies, plans, runs, aggregate results, preparation journal, documents, contributions, reports |
  | reviewer | names, accepts, amends or rejects each finding, signs off, accepts or rejects drafted texts |
  | decision-maker | validated findings, accepted texts and reports of signed-off runs |

- No screen shows an individual row, and a cell under five units is withheld.
- Run comparison, to see what changed between two runs of a study.
- An append-only audit log of every access.
- Interface in English and French. It loads nothing from another host.

### A study without writing a file

An analyst can create a study in the browser: describe the policy, send the files, say what
each column is, write the questions, check on the data. The result is an ordinary study pack.

- Columns that name or number somebody are flagged first. Until then no value is shown;
  afterwards, only values that five rows or more share.
- When each column was recorded (before the policy, by it, after it) is asked, never assumed.
- The analysis plan, other rules to simulate, documents, the coding of contributions and
  the names that matched nothing are also worked on in the browser.
- The local model may propose values from a pasted text and roles for columns. Nothing is
  applied without a click.

![Columns of a file: what identifies somebody, types, roles and when each was recorded](docs/images/builder.png)

### Optional local language model

If the organisation runs a model on its own network (Ollama, llama.cpp
server, vLLM), PoliSight can ask it to draft insights, implications,
recommendations and questions for experts. The model receives validated
aggregates only. Every figure in its answer is checked against the evidence,
every claim against a finding, and causal or labelling wording is refused.
The text stays a draft until a reviewer accepts it. A server outside the
network is refused. See `docs/LLM.md`.

Two other tasks give it texts, never rows of a file: answers from policy documents, and
the coding of open answers (next section).

### Effects, under a locked plan

When the policy and the data allow an evaluation design, PoliSight estimates effects:

- **Randomised experiment**: effect of being assigned and of treatment received,
  with strata, clusters, and a randomisation test when few clusters were drawn.
- **Matching and weighting**: regression, weighting, a doubly robust estimate and
  exact matching side by side, with a sensitivity analysis for what no file records.
- **Difference in differences**: units that entered at one date against units that
  did not, period by period, with a test of the trends before entry and a bootstrap
  when few clusters are observed.
- **Staggered entry**: units that entered at several dates, by an estimator that
  stays valid when effects differ between cohorts, checked by a second one.
- **Regression discontinuity**: units just above and just below the threshold of a
  rule, with tests of sorting around it and of the bandwidth.
- **Synthetic control**: places where a policy applies against a weighted average of
  other places that followed them before, with the same procedure repeated on every
  other place to judge what chance would give.
- **Interrupted time series**: a series before and after a date, with or without a
  comparison series; every declared event in the window is listed with the result.

The analysis plan is locked with a hash and a time before outcomes are analysed.
Every effect states what is estimated, for whom, its interval and its assumptions. A
result that fails a decisive diagnostic is shown as **not credible** and cannot be
accepted by anyone.

![An effect on the school pack: estimate by period since entry, interval and diagnostics](docs/images/effect.png)

### What another rule would do, and value for money

- **Simulation of a rule change**: eligibility rules are declared as data. PoliSight
  says how many units would enter and leave, who they are by group, and what it would
  cost, with nobody changing what they do.
- **Cost-effectiveness and cost-benefit**: declared costs, in constant prices and
  discounted, set against an effect that a reviewer has accepted. When the effect is not
  detected, no cost per unit is given. When the effect is an entered assumption, the
  result is a scenario and says so.

No discount rate, price or value is built in: each is declared with its source and listed
with the result.

### What the documents say, and what people say

- **Evidence library**: laws, decrees, programme rules and past evaluations (PDF with a
  text layer, Word, HTML, text) are stored on the server and searched by words, and by
  meaning when the model server offers embeddings. An answer quotes the documents, with
  the article and the page. Every quote is looked up again in the text, every figure too.
  When nothing supports an answer, it is "Not found in the documents".
- **Open answers, interviews, submissions**: contact details are removed, a person
  approves a codebook, and the local model codes each contribution with that closed list.
  A person codes a random sample without seeing the model's codes. A theme on which the two
  do not agree enough is **not credible**; without the sample, it stays a candidate.

Themes are counts of contributions, under the minimum cell rule. No contribution is quoted
in a finding, a report or an export.

### Which design the data allow

The design advisor judges every evaluation design from a table of rules: feasible,
feasible on conditions or not feasible, with the reason and the data that would
change the answer. For a study with a register of beneficiaries it also says what is
ready for an evaluation: segments to stratify on, a calendar of cohorts, a comparison
pool, an outcome observed after entry.

![Design advisor on the school pack: verdict and reason for each design](docs/images/advisor.png)

The case of the thesis has no comparison pool: for it, the advisor lists what is
missing, and no effect is estimated.

### Reports by evaluation question, and the follow-up of recommendations

- **Report by question**: for a study that declares evaluation questions, the report follows
  them. It starts with the answers in brief, from accepted results only, then gives the
  policy and its theory of change, the evaluation matrix, and for each question the
  design, the results and what cannot be concluded. Questions that could not be answered
  are listed with the data that would allow an answer.
- **In the application**, a decision-maker opens a study on its questions: what is
  answered, what awaits a reviewer, what the data cannot say.
- **Follow-up of recommendations**: owner, due date, status, and every change with its
  author. The list can be exported. PoliSight sends no message and no reminder.

### Plug-ins

A method that PoliSight does not ship can be added as a Python package, without touching
PoliSight. The advisor lists it, never above "feasible on conditions". `docs/PLUGINS.md` explains
how, with a complete example.

### Study packs

Everything specific to a policy is in a study pack (`packs/`): sources,
column headers, cleaning rules, mapping tables, linkage, variables. A pack is
declarative and carries no code. Six are shipped:

| Pack | Units | Sources | Text |
|---|---|---|---|
| `dz_startup_label` (the case of the thesis) | firms | four Excel registers | French and Arabic |
| `training_jobseekers` (a fictional second case) | individuals | CSV files, with a waiting list as comparison pool | English |
| `clean_air_regulation` (fictional, phase 2) | places, no list of beneficiaries | published-style statistics by district and year, a monthly series, a decree | English |
| `study_grant_threshold` (fictional, phase 2) | applicants on both sides of an income threshold | one CSV file of applications | none |
| `school_meals_rollout` (fictional, phase 2) | schools observed every year, districts entering in three waves | CSV files: school-year records, consultation answers | English |
| `reminder_letter_trial` (fictional, phase 2) | taxpayers drawn by lot to receive a letter | one CSV file, the trial register | none |

The second pack exists to show, and to test, that a new case needs no change
to the engine. The others belong to phase 2, which is turning PoliSight
into a general toolbox for policy evaluation (`docs/SPEC_PHASE2.md`): a policy
with no list of beneficiaries, a rule with a threshold, a phased roll-out, a
randomised trial. For each, the design advisor says which evaluation designs the
data allow and which questions cannot be answered. `packs/reminder_letter_trial/README.md`
goes from synthetic data to a reported effect, command by command.

```bash
polisight advise --pack packs/school_meals_rollout --run /tmp/polisight-meals/run
```

### Packaging

- A container image and a Compose file: the application and its PostgreSQL
  database, published on the local machine only.
- An offline bundle for servers without internet access
  (`tools/build_offline_bundle.py`).
- `polisight demo` for a single machine, with SQLite and synthetic data.
- Dependencies locked with hashes, and a licence check
  (`tools/check_licences.py`).

## How a study flows

```text
 registers ──► prepare ──► analyse ──► findings ──► disclosure gate ──► reports and exports
 (Excel, CSV)  journal     segments    four         minimum cell         HTML, Word, PDF
               linkage     atypical    filters      size of five         English and French
               pseudonyms  cohorts        │
                           topics         ▼
                                    expert review ──► sign-off ──► decision-maker view

 Zone A: unit level           Zone B: aggregate results      Zone C: what may leave
 (engine only, no screen)     (analyst, reviewer)            (decision-maker, exports)
```

## See it in two minutes

With Python 3.11 to 3.13 and Node 20 or later, on synthetic data only:

```bash
pip install -e ".[web]"
```

```bash
cd web && npm ci && npm run build && cd ..
```

```bash
polisight demo
```

The command writes synthetic data, creates four accounts (`admin`, `analyst`,
`reviewer`, `decider`), prints their password once, runs a first study and
serves the application on `http://127.0.0.1:8000`. Sign in as `reviewer` to
decide on the findings and sign off, then as `decider` to see what a
decision-maker receives. Everything lives under `~/.polisight-demo`; delete
that directory to start again.

To see effects estimated under a locked plan, run the demonstration on the school
pack (in its own directory), open the tab *Design advisor* as `analyst` and lock the plan:

```bash
polisight demo --home ~/.polisight-meals --pack school_meals_rollout --units 300
```

## Install on a server

```bash
mkdir -p secrets && (umask 077 && python3 -c "import secrets; print(secrets.token_urlsafe(32))" > secrets/db_password.txt)
```

```bash
POLISIGHT_DATA_DIR=/srv/polisight-data docker compose up -d --build
```

```bash
docker compose exec app polisight admin create-user --home /var/lib/polisight --username admin --role administrator
```

The stack is the application and its PostgreSQL database, published on this
machine only. `docs/ADMIN_GUIDE.md` covers TLS, the installation on a server
without internet access, backups, upgrades and the audit log.
`docs/USER_GUIDE.md` follows a study role by role.

## The command line, step by step

Everything the web application does is also a command.

```bash
pip install -e ".[dev]"
```

```bash
polisight synth --pack dz_startup_label --out /tmp/polisight-demo/data
```

```bash
polisight prepare --pack packs/dz_startup_label --data /tmp/polisight-demo/data --out /tmp/polisight-demo/run --vault /tmp/polisight-demo/vault --audit
```

```bash
polisight analyse --pack packs/dz_startup_label --run /tmp/polisight-demo/run
```

```bash
polisight report --pack packs/dz_startup_label --run /tmp/polisight-demo/run
```

The run directory holds the journal of every transformation, the quality
audit, the variable dictionary, the pseudonymised study table and the analysis
matrices, then the aggregate results (`results/`) and the findings with their
four filters (`findings.json`). `exports/` holds what may leave the analysis
store: tables that passed the disclosure gate, the findings, the reports and
a manifest. The vault holds the encrypted correspondence table and its key;
keep it apart from the run directory.

Drafts from a local model, tried here against the stub server shipped with
the project (first command in one terminal, second in another):

```bash
polisight llm stub --port 11435
```

```bash
polisight llm draft --pack packs/dz_startup_label --run /tmp/polisight-demo/run --base-url http://127.0.0.1:11435/v1 --model stub --include-candidates
```

Effects under a locked plan: `packs/reminder_letter_trial/README.md` and
`packs/school_meals_rollout/README.md` give the commands, from synthetic data to a
report. Questions to documents: `packs/clean_air_regulation/README.md`. Coding of open
answers: `packs/school_meals_rollout/README.md`. Reading PDF needs the extra `library`
(`pip install -e ".[library]"`); the container image has it.

To serve the application on an instance of your own instead of the
demonstration:

```bash
polisight admin create-user --home /tmp/polisight-home --username admin --role administrator
```

```bash
polisight serve --home /tmp/polisight-home --packs packs --data-root /tmp/polisight-demo
```

### Real data

Real data stay outside this repository, always. Pass their directory with
`--data`. Commands print aggregate results only: counts, shapes, pass or fail.

## Guarantees and the tests behind them

Each promise is a test that runs on every change.

| Guarantee | Check |
|---|---|
| Replication mode gives the same results as the unchanged thesis script | `pytest -m oracle` |
| Two runs give identical artefacts, reports included | `pytest -m determinism` |
| No cell under five in any export or model input | `pytest -m disclosure` |
| Generated text is checked, and no request leaves the network | `pytest -m guardrails` |
| The whole pipeline works with outbound connections blocked | `pytest -m no_egress` |
| Roles, zones, review and audit log | `pytest tests/test_web.py` |
| The interface works end to end, in English and French | `pytest -m e2e` |
| A second case needs no change to the engine | `pytest -m generality` |
| Impact estimators agree with published packages, in a CI job of their own | `pytest tests/test_oracle_impact.py` |
| Impact estimators recover planted effects, and their intervals hold what they promise | `pytest -m recovery`, `pytest -m coverage` |
| A violated assumption that can be seen makes the result not credible | `pytest -m diagnostics` |
| No effect without a locked plan, a checklist and a reviewer | `pytest -m impact` |
| Simulations and costs match figures worked out apart, and use accepted effects only | `pytest -m "simulation or economics"` |
| The report follows the questions, and quotes in brief accepted results only | `pytest tests/test_questions.py` |
| The history of a recommendation cannot be rewritten | `pytest tests/test_followup.py` |
| A plug-in is found, advised and run without a change to the engine | `pytest tests/test_plugins.py` |
| No coding without an approved codebook, agreement measured, no quotation in any export | `pytest -m qualitative` |
| Answers quote words that stand in the documents, or say that nothing was found | `pytest tests/test_library.py` |
| A study created in the browser, uploads, the plan editor, the coding of a sample; no name in the audit log | `pytest tests/test_builder.py tests/test_workbench.py` |
| Demonstration, schema version, Compose file, open-source files | `pytest -m packaging` |
| No data file outside the directories for synthetic and public aggregate data | `python tools/check_data_files.py` |

## Documentation

| | English | Français |
|---|---|---|
| User guide, role by role | [USER_GUIDE.md](docs/USER_GUIDE.md) | [USER_GUIDE.fr.md](docs/USER_GUIDE.fr.md) |
| Administrator guide | [ADMIN_GUIDE.md](docs/ADMIN_GUIDE.md) | [ADMIN_GUIDE.fr.md](docs/ADMIN_GUIDE.fr.md) |
| The method | [METHOD.md](docs/METHOD.md) | |
| Specification | [SPEC.md](docs/SPEC.md), [SPEC_PHASE2.md](docs/SPEC_PHASE2.md) | |
| Local language model | [LLM.md](docs/LLM.md) | |
| Adding a method as a plug-in | [PLUGINS.md](docs/PLUGINS.md) | |
| Dependencies and licences | [DEPENDENCIES.md](docs/DEPENDENCIES.md) | |
| Where the work stands | [PROGRESS.md](docs/PROGRESS.md) | |
| Changes | [CHANGELOG.md](CHANGELOG.md) | |

## Status

The milestones of both specifications (`docs/SPEC.md`, section 11, and
`docs/SPEC_PHASE2.md`, section 16) are built. No version is released yet, and the
replication on the data of the thesis is still to be reported by the author, as is a run of
the evaluation harness on a real model. `docs/PROGRESS.md` says where the work stands.

## Contributing

See `CONTRIBUTING.md` and `CODE_OF_CONDUCT.md`. Never attach real data to an
issue. Security reports are private (`SECURITY.md`). To cite the software:
`CITATION.cff`.

The screenshots are regenerated with `web/e2e/screenshots.cjs` from two
demonstration instances; the header of the script gives the commands.

## Licence

Code: MIT (`LICENSE`). Documentation: CC BY 4.0. The material under
`reference/replication_package/` keeps its own licence file.
