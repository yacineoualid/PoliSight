# PoliSight

[Français](README.fr.md)

**Evaluate a public policy with the data you already hold, without any of it leaving the
building.**

PoliSight is a toolbox for evaluating public policies. You describe the policy, the data at
hand and the questions to answer. It says which questions these data can answer and with
which method, estimates effects when that is possible, and describes who the policy reaches
when a register of beneficiaries exists. Each question ends with a text in plain words: the
answer, how sure we are, and what cannot be concluded. No result reaches a decision-maker before
a reviewer has accepted it.

It runs on **one evaluator's laptop** or on **an organisation's server**. A local language model,
Gemma 4, can word the texts. It is optional, and what you give it stays on your computer or on the
organisation's network.

![An evaluation question as a decision-maker reads it: the answer in brief, what was observed, how sure we are, what cannot be concluded](docs/images/questions.png)

*All screenshots show synthetic data produced by the generators shipped with the project.*

## What you can ask

| Your question | What PoliSight does |
|---|---|
| Who does the policy reach? | Groups of similar beneficiaries, atypical cases, change from one entry cohort to the next, themes of free texts |
| The policy has not started: how should we evaluate it? | Designs compared, how many units are needed, the data to ask for, and a protocol sealed before the data |
| Can its effect be measured with our data? | A verdict for each evaluation design, with the reason and the data that are missing |
| Does it work, and for whom? | Seven designs, from the randomised experiment to the interrupted time series, under a plan locked in advance |
| What would another rule change? | Who would enter, who would leave, and what it would cost |
| Is it worth its cost? | Cost-effectiveness and cost-benefit, from costs that you declare |
| How does it work, and which step is not documented? | The theory of change, with the accepted results placed on each link and what nobody has examined |
| What do the laws and past reports say? | Answers that quote the documents, with the article and the page |
| What do people say about it? | Themes of open answers, with a measure of how far the coding can be trusted |
| What does it all mean, in plain words? | A text for each question, in English and French, with how sure we are and what cannot be concluded |
| What should be done next? | Points to consider for this kind of policy, and recommendations followed up with an owner and a date |

## Two ways to use it

| | On your own computer | On a server |
|---|---|---|
| For | one evaluator, alone or with a colleague who reviews on the same computer or on their own | an organisation, with separate analysts, reviewers and decision-makers |
| Installation | an installer for Windows, without administrator rights; a package for Mac and Linux | Docker Compose, with or without internet access |
| Review | you may analyse and review; every report then says that the same person did both. Or a colleague reviews from their own computer: a file goes, an answer comes back | the person who reviews is not the one who analysed |
| Language model | a page installs Gemma 4 and tests it on your computer | the model server of your organisation |
| Start here | [Install on your own computer](#install-on-your-own-computer) | [Install on a server](#install-on-a-server) |

To look around first, on invented data: [See it in two minutes](#see-it-in-two-minutes).

## Contents

- [Two ways to use it](#two-ways-to-use-it)
- [Why PoliSight](#why-polisight)
- [What it does not do](#what-it-does-not-do)
- [How a study flows](#how-a-study-flows)
- [Features](#features)
- [Install on your own computer](#install-on-your-own-computer)
- [See it in two minutes](#see-it-in-two-minutes)
- [Install on a server](#install-on-a-server)
- [The command line, step by step](#the-command-line-step-by-step)
- [Guarantees and the tests behind them](#guarantees-and-the-tests-behind-them)
- [Documentation](#documentation)
- [Status](#status)
- [Contributing](#contributing) and [Licence](#licence)

## Why PoliSight

Administrations hold a great deal of data on their policies and rarely evaluate with it.
The files hold personal data and cannot leave. The methods need specialists. And a young
policy often cannot be evaluated yet: no outcome is observed, nobody can serve as a
comparison, the rules are still changing.

PoliSight started from a doctoral thesis on that last case: unsupervised learning for the
evaluation of public policies, applied to the Algerian start-up label scheme
(`docs/METHOD.md`). It then grew into a general toolbox. Its principles:

- **Say what cannot be known.** When the data do not allow an answer, the study says so, with
  what would be needed. A policy too young for an evaluation can still be described.
- **Decide on the method before seeing the result.** Effects are estimated under a plan that
  is locked with its hash and its time.
- **Make every result accountable.** A result is a *finding*, with its evidence and its
  limits. Nothing reaches a decision-maker without a named reviewer's decision.
- **Say how sure we are.** Each answer carries its place on a scale (solid, with reservations,
  fragile), worked out from its evidence by written rules.
- **Keep the data at home.** No hosted service, no telemetry, and no figure that rests on
  fewer than five units.
- **Be reusable.** Everything specific to a policy lives in a study pack. A new policy needs a
  new pack and no change to the engine.

## What it does not do

- It never presents a description as an effect. An effect is reported only when a declared
  evaluation design produced it, with its assumptions, diagnostics and interval.
- It does not hide a result that fails its checks. The result is shown as **not credible**, and
  nobody can accept it.
- It does not score, rank or label individual units. No unit is called a fraud or a failure.
  An atypical case is a case to look at.
- Its segments are not administrative categories and are not meant to become eligibility
  rules.
- It does not need a language model. If one is used, it runs on your computer or on the
  organisation's network, only drafts or proposes, and never decides which method is valid nor how
  sure we are.

## How a study flows

```text
 1 declare ───► 2 prepare ───► 3 advise ───► 4 plan ─────► 5 analyse ───► 6 review ───► 7 report
 policy         clean, link    which         designs and   effects,       accept,       by question,
 data           pseudonymise   designs the   outcomes,     simulations,   amend or      for the
 questions      journal        data allow    then locked   costs, texts   reject        decision-maker

 Zone A: unit level              Zone B: aggregate results        Zone C: what may leave
 (engine only, no row shown)     (analyst, reviewer)              (decision-maker, exports)
```

When there is a register of beneficiaries, the description of who the policy reaches needs no
plan: it is made at each run. Whatever leaves zone A passes the minimum cell size of five.

## Features

### Create a study in the browser

An analyst describes the policy, sends the files, says what each column is, writes the
questions, and checks on the data. No file to write: the result is an ordinary study pack.

- Columns that name or number somebody are flagged first. Until then no value is shown;
  afterwards, only values that five rows or more share.
- Files of Excel, CSV, Stata, SPSS and Parquet. Labels replace codes, and the values that a file declares as missing
  are counted.
- When each column was recorded (before the policy, by it, after it) is asked, never assumed.
- When files are linked by name, the names that found no match are decided on by a person.

![Columns of a file: what identifies somebody, types, roles and when each was recorded](docs/images/builder.png)

### Plan before the data

What decides whether an effect can be measured is chosen before a policy starts. Describe the data you
expect, compare up to four ways of doing it, and choose a design for each question.

- **The same rules as with data** say which designs are possible, and what can still be obtained.
- **How many units**: the smallest effect that the study could detect, and the size needed for the one
  that matters. Each figure entered gives its source; PoliSight proposes none.
- **The data to ask for**, with the question that fails without each one.
- **A protocol** in English or French (Word, HTML, PDF), sealed with its hash and its time. When the data
  arrive, the report says what changed since.

![Designs and size of a planned study: the smallest effect it could detect, and the size needed](docs/images/planning.png)

### Know what the data allow

The design advisor judges every evaluation design from a table of rules: feasible, feasible on
conditions or not feasible, with the reason and the data that would change the answer. Where
the data allow it, it gives the smallest effect that could be detected. It lists the questions that cannot be
answered.

![Design advisor on the school pack: verdict and reason for each design](docs/images/advisor.png)

### Estimate effects, under a locked plan

| Design | Compares |
|---|---|
| Randomised experiment | those drawn by lot with those who were not; strata, clusters and partial compliance included |
| Matching and weighting | participants with similar non-participants, by several estimators side by side, with a sensitivity analysis for what no file records |
| Difference in differences | those who entered at one date with those who did not, before and after |
| Staggered entry | units that entered at several dates, by an estimator that stays valid when effects differ between cohorts |
| Regression discontinuity | those just above with those just below the threshold of a rule |
| Synthetic control | places under the policy with a weighted average of other places that followed them before |
| Interrupted time series | a series after a date with what its earlier trend announced |

The plan is written on screen, checked, then locked before outcomes are analysed. To change
it, it is amended in another run, with a reason, and both plans are kept.

![Analysis plan: the question, the design with the advisor's verdict, the outcome and the groups](docs/images/plan.png)

Every effect states what is estimated, for whom, its interval, its assumptions and its
diagnostics. When no effect is detected, it says so and, where it can, gives the size that would
probably have been.

![An effect on the school pack: estimate by period since entry, interval and diagnostics](docs/images/effect.png)

### Test another rule, and compare costs with results

- **Simulation of a rule change**: eligibility rules are declared as data. PoliSight says how
  many units would enter and leave, who they are by group, and what it would cost, with
  nobody changing what they do.
- **Cost-effectiveness and cost-benefit**: declared costs, in constant prices and discounted,
  set against an effect that a reviewer has accepted. When the effect is an entered
  assumption, the result is a scenario and says so.

No discount rate, price or value is built in: each is declared with its source and listed with
the result.

### Use documents, and what people write

- **Documents**: laws, decrees, programme rules and past evaluations (PDF with a text layer,
  Word, HTML, text). An answer quotes them, with the article and the page. Every quote and
  every figure is looked up again in the text. When nothing supports an answer, it is "Not
  found in the documents".
- **Open answers, interviews, submissions**: contact details are removed, a person approves a
  codebook, and a local model codes each contribution with that closed list. A person codes
  a random sample without seeing what the model gave. A theme on which the two do not agree
  enough is not credible.

Themes are counts of contributions, not shares of a population. No contribution is quoted in a
finding, a report or an export. Answers and coding need a local model; the rest of PoliSight does
not.

### Describe who the policy reaches

For a policy with a register of beneficiaries, with the method of the thesis:

- **Segments**: k-means, Ward hierarchical clustering and Gaussian mixtures, compared on
  quality indices and on stability under resampling.
- **Atypical cases**: flagged only when two of three detectors agree.
- **Cohorts**: how the composition of entrants changes over time.
- **Text**: topics in free-text descriptions (in the thesis case, French and Arabic).

![Overview of a run: where it stands, the next step, and every page of the study in the menu](docs/images/overview.png)

<details>
<summary>Two more screens: the groups, and how entrants change</summary>

![Structure: segment shares, silhouette and stability](docs/images/structure.png)

![Dynamics tab: composition of entry cohorts over time](docs/images/dynamics.png)

</details>

### Review before anyone relies on it

Each result stays a candidate until a reviewer accepts it, accepts it with an amendment or
rejects it, then signs off the run. For an effect, the reviewer first answers a checklist: is
the assignment described what really happened, is each assumption plausible.

![Findings and review: a reviewer decides on each finding](docs/images/review.png)

**Alone on your computer?** A colleague can review from theirs. PoliSight writes a file of released results, without
data nor names of columns. You send it. Their answer is signed: you compare a code by telephone, then record it.

![An answer from a colleague: who decided what, and the code to compare before recording it](docs/images/exchange.png)

### Read each question in plain words

Each evaluation question has its text, built from the accepted results. Five templates follow the
type of question: the effect of a policy, who it reaches, another rule, costs and results,
documents and voices.

| Section | Written by |
|---|---|
| Answer in brief, what was observed, what to look at next | PoliSight, or a local model once a reviewer has accepted its words |
| How sure we are, what cannot be concluded | PoliSight, always, from written rules |

- The method and the interval follow each sentence on an effect, whoever wrote it.
- When a result changes, the text that rests on it is no longer shown.
- **Points to consider** go with each kind of policy: take-up, behaviour around a threshold, upkeep.
  The evaluator ticks them, comments them, and chooses what the report shows.

[TEXTS_BY_QUESTION.md](docs/TEXTS_BY_QUESTION.md) gives the templates, the scale and the points.

### Say how the policy works, step by step

An effect at the end of a path does not say through which step it came. Accepted results are placed on each link
of the theory of change: for it, against it, or without settling it, with a sentence that says why. A reviewer
decides.

- **A state, never a score**: documented, contradicted, both ways, not settled, or examined by nobody.
- **Other explanations** receive evidence in the same way.
- Evidence falls with the result that it rests on. No text says that the policy "contributed": such words are for
  a measured effect.

![Theory of change with the state of each link, and the evidence placed on it](docs/images/theory.png)

### Report, and follow up

- **Report by evaluation question**: answers in brief, from accepted results only; the policy
  and its theory of change; the evaluation matrix; for each question its text, the design and
  the results. In English and French, as HTML, Word and PDF.
- **Decision-maker's view**: what is answered, what awaits a reviewer, what the data cannot
  say. Accepted results and texts, and nothing else.
- **Recommendations**: owner, due date, status, and every change with its author. PoliSight sends
  no message and no reminder.
- **Tables and charts to take away**: Excel, CSV, PNG, SVG. A picture carries its source and its state inside the
  image, and that of an effect its design and its interval.

![A chart taken away: title, interval, state, design and source are in the image](docs/images/picture.png)

![Decision-maker view, in French, after sign-off](docs/images/decision-maker-fr.png)

### Let a local model word it, if you wish

Gemma 4, on an ordinary computer without a graphics card, can word the texts of the questions,
answer from your documents, and code open answers. On a server, any model that the organisation runs
(Ollama, llama.cpp server, vLLM) does the same; a server outside the network is refused.

![A draft of Gemma 4 E4B next to the sections that PoliSight writes: a reviewer accepts, edits or rejects each one](docs/images/draft.png)

- **PoliSight builds, the model words.** The model receives accepted aggregate results, passages of
  documents, contributions without contact details, and summaries of columns. Never a row of a file.
- **Everything it writes is checked.** Every figure against the evidence, every quote against the
  text. Wording that claims an unsupported effect or labels people is refused.
- **It proposes, you decide.** A text is a draft until a reviewer accepts it.

On your own computer, a page installs the model: it says what your computer can run, what it would
download, from where and under which licence, and does it after your yes. It then tests the model on
invented texts, and PoliSight offers it only for what it does well enough.

![The assistant: what the computer can run, and what the model was found good enough for](docs/images/assistant.png)

| Measured on four cores, 16 GB of memory, no graphics card | Gemma 4 E2B | Gemma 4 E4B |
|---|---|---|
| To download | 3.4 GB | 5.2 GB |
| One text | about 30 seconds | about one minute |
| Texts of the questions | good enough | good enough |
| Answers from documents | read closely | good enough |
| Coding of open answers | good enough | good enough |

These verdicts come from six invented questions and a few invented texts. They are a safeguard, not a
guarantee: a sentence can pass every check and still be badly put.

Drafting insights and recommendations for a whole study is another matter: both models repeat the figures and
rarely conclude. In two runs each, they covered 3 to 7 of the 18 insights that an expert expected. PoliSight does not offer it with the model of a personal computer, only with the one that an
organisation runs on its server. `docs/LLM.md` explains the checks and
their limits, and `docs/SPEC_PHASE3.md` (sections 13.1, 14.1 and 16.1) gives every measure.

### Control who sees what

| Role | Access |
|---|---|
| administrator | accounts, audit log, model server, uploaded files (names and sizes); no study content |
| analyst | studies, plans, runs, aggregate results, preparation journal, documents, contributions, reports |
| reviewer | names, accepts, amends or rejects each finding, signs off, accepts or rejects drafted texts |
| decision-maker | validated findings, accepted texts and reports of signed-off runs |
| evaluator, on a personal computer only | analyst, reviewer and administrator at once; every report says so |

- Identifiers are replaced by pseudonyms. The correspondence is encrypted and kept in a vault
  apart from the analysis.
- Tables, charts, exports and model inputs pass a gate with a minimum cell size of five and
  complementary withholding.
- Every transformation is in a journal and every access in an append-only audit log. The same
  run gives the same reports, byte for byte.

### Adapt it to your case

**Study packs** (`packs/`) hold everything specific to a policy: sources, headers, cleaning rules,
linkage, variables, questions. A pack is declarative and carries no code. Six are shipped, all but
the first fictional:

| Pack | Case | What it shows |
|---|---|---|
| `dz_startup_label` | start-up label scheme, the case of the thesis (synthetic data here) | description of beneficiaries from four Excel registers, texts in French and Arabic |
| `training_jobseekers` | training for jobseekers | matching and difference in differences, with a waiting list as comparison |
| `reminder_letter_trial` | reminder letter drawn by lot | randomised experiment |
| `study_grant_threshold` | grant under an income threshold | regression discontinuity, simulation of another threshold, cost-effectiveness |
| `school_meals_rollout` | meals rolled out by district in three waves | staggered entry, cost-benefit, coding of open answers |
| `clean_air_regulation` | regulation of places, no list of beneficiaries | difference in differences, synthetic control, time series, questions to a decree |

The README of a pack gives its commands, from synthetic data to a report.

**Plug-ins**: a method that PoliSight does not ship can be added as a Python package.
`docs/PLUGINS.md` explains how, with a complete example.

## Install on your own computer

Windows 10 or 11, 8 GB of memory, 2 GB of free disk. No administrator rights, no Python.

1. Get the installer, `PoliSight-0.2.0-windows-x64.exe`, from the
   [page of releases](https://github.com/yacineoualid/PoliSight/releases).
2. Open it. Windows may warn that it does not know the publisher: the guide says how to check the file
   first.
3. Start PoliSight from the menu, choose your name and a password, and add a demonstration.
4. If you wish, open "PoliSight - language model" from the menu to add Gemma 4. For a computer without
   internet access, prepare a USB key on another one.

Your files stay on the computer. [PERSONAL_GUIDE.md](docs/PERSONAL_GUIDE.md) gives every step, the
protection of the disk, and the installation on a Mac or on Linux.

## See it in two minutes

With Python 3.11 to 3.13 and Node 20 or later, on synthetic data only:

```bash
pip install -e ".[web]"
```

```bash
cd web && npm ci && npm run build && cd ..
```

Then an evaluation of effects, on the school pack:

```bash
polisight demo --home ~/.polisight-meals --pack school_meals_rollout --units 300
```

The command writes synthetic data, creates four accounts (`admin`, `analyst`, `reviewer`,
`decider`), prints their password once, runs a first study and serves the application on
`http://127.0.0.1:8000`.

1. As `analyst`, open the run, then the page *Analysis plan*, and lock the plan.
2. As `reviewer`, open *Findings and review*, decide on the results and sign off.
3. As `decider`, read the study by question.

For the description of a population, as in the thesis, stop that one and run:

```bash
polisight demo
```

As `analyst`, *New study* also lets you create a study from a file of your own. Everything lives
under `~/.polisight-meals` and `~/.polisight-demo`; delete these directories to start again.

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

The analyses can all be run from the command line. The guided creation of a study, the
decisions on unmatched names and the follow-up of recommendations exist in the web
application only.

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
| Before the data, the advisor says the same as with them, sizes hold in simulated studies, and a sealed protocol cannot be edited | `pytest -m planning` |
| The same study gives the same run from CSV, Excel 97, Stata, SPSS and Parquet; a workbook holds no small cell and no formula | `pytest -m formats` |
| A review file holds released results only; an answer that was changed, or that is about something else, is refused | `pytest -m exchange` |
| Evidence on a link of the theory of change is never worded as an effect, never scored, and falls with its result | `pytest -m theory` |
| Simulations and costs match figures worked out apart, and use accepted effects only | `pytest -m "simulation or economics"` |
| The report follows the questions, and quotes in brief accepted results only | `pytest tests/test_questions.py` |
| Each question has its text, no draft is shown before it is accepted, and a text falls with its results | `pytest -m readings` |
| Alone on a computer, one person analyses and reviews, and every report says so | `pytest -m personal` |
| Only the assistant downloads, after a yes, from a closed list, and a model is offered for the uses that its test allowed | `pytest -m setup` |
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
| PoliSight on your own computer | [PERSONAL_GUIDE.md](docs/PERSONAL_GUIDE.md) | [PERSONAL_GUIDE.fr.md](docs/PERSONAL_GUIDE.fr.md) |
| Administrator guide | [ADMIN_GUIDE.md](docs/ADMIN_GUIDE.md) | [ADMIN_GUIDE.fr.md](docs/ADMIN_GUIDE.fr.md) |
| The method | [METHOD.md](docs/METHOD.md) | |
| Specification | [SPEC.md](docs/SPEC.md), [SPEC_PHASE2.md](docs/SPEC_PHASE2.md), [SPEC_PHASE3.md](docs/SPEC_PHASE3.md), [SPEC_PHASE4.md](docs/SPEC_PHASE4.md) | |
| Texts by question: templates, scale, points | [TEXTS_BY_QUESTION.md](docs/TEXTS_BY_QUESTION.md) | |
| Local language model | [LLM.md](docs/LLM.md) | |
| Adding a method as a plug-in | [PLUGINS.md](docs/PLUGINS.md) | |
| Dependencies and licences | [DEPENDENCIES.md](docs/DEPENDENCIES.md) | |
| Where the work stands | [PROGRESS.md](docs/PROGRESS.md) | |
| Release notes of the next version, in draft | [RELEASE_NOTES.md](docs/RELEASE_NOTES.md) | [RELEASE_NOTES.fr.md](docs/RELEASE_NOTES.fr.md) |
| Changes | [CHANGELOG.md](CHANGELOG.md) | |

## Status

The four phases are built: the method of the thesis, the toolbox for evaluation, the texts by question with the
personal computer and the local model, then what evaluators do before and after an analysis (planning, how a policy
works, a review from another computer, the files of other tools). Everything is tested on synthetic data, on Linux
and on Windows. Version `0.2.0` holds all of it. Four checks have not been made yet:

- the replication on the real data of the thesis, which only its author can run;
- the installer and the assistant in the hands of other people: so far the author alone installed version `0.2.0`
  and Gemma 4 E4B on their own PC, and both worked;
- the language layer with a large model on a server: so far it was tried with two light ones;
- what version `0.2.0` brought in the hands of evaluators, with their own files of Stata or SPSS and a colleague of
  theirs.

`docs/PROGRESS.md` says where the work stands. The four specifications are `docs/SPEC.md`,
`docs/SPEC_PHASE2.md`, `docs/SPEC_PHASE3.md` and `docs/SPEC_PHASE4.md`.

## Contributing

See `CONTRIBUTING.md` and `CODE_OF_CONDUCT.md`. Never attach real data to an
issue. Security reports are private (`SECURITY.md`). To cite the software:
`CITATION.cff`.

The screenshots are regenerated with `web/e2e/screenshots.cjs` from two demonstration instances, a
local model and the assistant; the header of the script gives the commands.

## Licence

Code: MIT (`LICENSE`). Documentation: CC BY 4.0. The material under
`reference/replication_package/` keeps its own licence file.
