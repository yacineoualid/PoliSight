# PoliSight phase 4: specification

Status: approved by the author with the proposed defaults of section 12 (all ten questions). Decisions taken while building each milestone will be recorded from section 13 on; where one differs from the text above it, the later section says so.

Request of the author (31 December 2026): what would make PoliSight more useful for evaluators. Four additions were proposed and retained: plan an evaluation before any data exist, weigh the evidence along the theory of change, have a colleague review from their own computer, and work with the tools that evaluators already use.

`docs/SPEC.md`, `docs/SPEC_PHASE2.md` and `docs/SPEC_PHASE3.md` stay valid except where section 9 changes them. Other documents cite the sections of this one as "P4 section n".

---

## 1. What this specification rests on

Trials made on 31 December 2026, on invented data and on the shipped packs. They are small programs, not product code.

### 1.1 The advisor works without data

The decision table reads 49 facts about a policy and its data. Today they are counted in files. Typed by hand instead, for four imaginary policies, they give sensible verdicts with no change to the table:

| Imaginary policy | Verdict |
|---|---|
| 400 people drawn by lot, outcome recorded before and after | randomised experiment feasible |
| The same with 40 people | not feasible: too few units in a group |
| Everybody at once, nothing recorded before | no design among the four that fit such a file |
| 60 places in three waves, 20 never covered | staggered entry, on conditions |

What blocks a study without data today is elsewhere: `builder/draft.py` refuses it ("the study has no data yet: add a file").

### 1.2 The size of a study: a usual formula that promises too much

Formulas that need no data were compared with simulated studies. Each figure is the share of studies that find an effect which the formula calls detectable. It should be 0.80.

| Case | Share found |
|---|---|
| Two groups, clusters, partial take-up, a share in percent (6 cases) | 0.78 to 0.80 |
| Before and after with a comparison group, units that differ in a lasting way | 0.78 to 0.81 |
| The same, with an outcome that drifts from period to period | **0.16 and 0.41** |

The last line is not a detail. Income, employment and attendance do drift: a period looks more like the one before than like the first. The usual formula holds one correlation for all pairs of periods, and real series do not. The defect is known (Burlig, Preonas and Woerman, NBER working paper 26250).

Three calculations were then compared on ten kinds of outcome and length, with both references that a before-after comparison can use (20 cases):

| Calculation | Share found |
|---|---|
| Usual formula | 0.12 to 0.80 |
| **PoliSight today**: spread of the change between two consecutive earlier periods | 0.40 to 1.00 |
| The correlation between every pair of periods, with a part that lasts and a part that fades | **0.78 to 0.82** |

With the reference that PoliSight itself uses, the last period before the start, today's figure gives 0.60 to 0.94. **So the "smallest detectable effect" that the advisor shows for difference in differences and staggered entry can be too optimistic, by up to 22 % in these cases, when an outcome moves slowly.** No estimate, interval or verdict depends on it. The user guide now says so, and milestone 19 corrects it.

### 1.3 A review far from the data

The run of a demonstration was cut down to its released results, and the review was made on that copy.

| Tried | Result |
|---|---|
| Accept every result, answer the checklist, sign off | works, on two studies (16 and 3 results) |
| Bring the decisions back to the complete run | same status for every result |
| Size of the file to send | 28 and 13 kB |
| Scan for cells under the minimum | PASS |
| Pages by question | work with the complete study pack, **not** with a pack without its sources: the loader refuses it |
| Reports after review, from the copy alone | **not possible**: they are built from tables that stay with the run |

Two things must stay out of the file. The complete pack holds the names of columns, corrections of values and lists of names. `advice.json` holds the counts behind the verdicts, which the application already hides.

### 1.4 The files of other tools

| Format | Read by | To add on Windows | Tried here |
|---|---|---|---|
| Stata `.dta` | pandas, already present | nothing | labels, dates, accents and Arabic kept |
| SPSS `.sav` | pyreadstat, Apache 2.0 | 2.2 MB | the same |
| Excel 97 `.xls` | xlrd, BSD | 0.1 MB | not tried |
| Parquet | fastparquet and cramjam, Apache 2.0 and MIT | 2.5 MB | read correctly |
| Parquet | pyarrow, Apache 2.0 | 30 MB, for an installer of 75 | not tried |

- **SPSS files declare missing values, and the library removes them in silence.** An income of 99999 declared as missing came back empty, with nothing said. It has to be counted.
- **Writing Excel naively is dangerous.** A cell that holds the text `=1+1` was written as a formula. Typed as text, it was not.

### 1.5 The theory of change as it stands

Three of the six shipped packs declare one: 11 steps, 8 links, an assumption on 4 of them. Results can be placed by rule on 3 steps, those with an indicator. **No link can be filled by rule**: a measured effect says that the policy changed an outcome, not through which step. A person has to say what a result means for a link.

### 1.6 Not checked

- No evaluator was asked. The order of the additions is a judgement (section 12, question P1).
- pyreadstat and fastparquet were tried on Linux only. No file from a real statistical office was read.
- Section 5 borrows from contribution analysis (J. Mayne, ILAC Brief 16, 2008), known here through summaries only. The author's reading of that section matters more than the others.

---

## 2. Principles

1. **Planned is not found.** A figure worked out before the data is a projection. It never appears among results.
2. **Every number entered has a source.** PoliSight proposes no spread, no correlation and no size of effect.
3. **Evidence on a link is not a measure of effect.** The wording comes from a closed list and never says that the policy "contributed", "led to" or "caused".
4. **Only released results travel.** A person sends the file. PoliSight does not.
5. **Nothing is lost in silence.** What a format holds and PoliSight does not keep is counted in the journal.

Out of scope: collecting data (forms, surveys in the field); drawing a sample or a lot (question P4); an opinion of the language model on a design, a link or a size; a review through a website; pictures in the Word report; a shared study that two people edit.

---

## 3. Before starting

`main` holds the number `0.1.0` and is not published. The first commit of milestone 19 would put new work under that number. Either `0.1.0` is published first (default), or the number becomes `0.2.0.dev0` and `0.1.0` is dropped. `docs/RELEASING.md`, step 5, gives the change. (Done: `0.1.0` was published on 31 December 2026.)

---

## 4. Milestone 19: plan an evaluation before the data

### 4.1 Where it starts

"Create a study" asks one more question: "I have data" or "I am planning". The second opens the same pages (policy, questions, theory of change) and replaces the files by **expected data**. What is typed stays in the draft of the study, where declarations are kept already: no run, no vault, no pack until there is a file.

For each expected file: what a row is, how many units inside and outside the policy, clusters or places, periods before and after, what will be recorded and when, who holds it, and when it would be available.

### 4.2 The advice

The same table, the same thresholds, the same words. The facts come from the declaration instead of a file.

- What is not declared counts as absent. The verdict then says what to record, which is what an evaluator needs at that stage.
- Each verdict opens with "If the data are as you describe".
- A remedy that depends on the start of the policy (a draw by lot, a baseline) is marked "still possible" or "too late", from the date declared.
- Up to four versions of the plan are kept side by side: drawn by lot, in waves, by a threshold, everybody at once.

### 4.3 How many units

| Design | Calculation |
|---|---|
| Experiment | two groups, with clusters, take-up and loss to follow-up |
| Matching and weighting | the same, shown as a best case: it takes no account of units without a match |
| Difference in differences, staggered entry | from the correlation between every pair of periods, with a lasting part and a fading part (section 1.2) |
| Regression discontinuity | the calculation of the advisor, on the units expected near the threshold |
| Synthetic control, time series | no figure: the shortest series that the table accepts, and what to collect. With an earlier series, a study with data gives the figure |

The evaluator enters each number with its source, as in the pages on costs, as a value or as a range. Two answers: the smallest effect that could be detected with this size, and the size needed for the effect that would matter to the decision. With ranges, the table shows both ends. **If a before-after design is retained and nothing is said about how the outcome drifts, there is no figure**, and the page says why.

The same calculation then replaces the one of the advisor for studies with data: the correlations are read in the periods before the start. The correction is recorded in `CHANGELOG.md`, and the figures of the shipped packs before and after are given in this document.

### 4.4 The data to ask for

One table by file: what to record, for whom, when, who holds it, and which question fails without it. It is derived from what each method declares that it needs (`MethodSpec.requires`) and from the remedies of the table. Nothing is written twice.

### 4.5 The protocol

A document in English or French (Word, HTML, and PDF where it exists today): the policy, the theory of change, the questions with their outcomes, the design retained and those that were not, the size with its sources, the data to collect, the analyses planned, the calendar, the protection of the data, and **what the study will not be able to conclude**.

- It can be **sealed**: hash, time, author. A sealed protocol is never edited. An amendment names its parent and gives its reason, as a plan does.
- A clock can be changed on one's own computer. The page says that a seal does not prove a date to others, and that a public register of studies does.
- **It does not replace the locked plan.** The plan names real files, and no effect is estimated without it.

### 4.6 When the data arrive

The files are added to the same draft. The study keeps its protocol, and shows expected against found: units, periods, verdicts, detectable effect. When the plan is locked, its differences with the protocol are listed, and the report has a part "What changed since the protocol". A study without a protocol is unchanged.

Accepted when: a study is planned, sealed and exported in the browser, in both languages, without a file; the same draft then receives the files of `training_jobseekers`, and the report lists the differences; `pytest -m planning` finds, for each design with a figure, a share of 0.77 to 0.83 in simulated studies, drifting outcomes included.

---

## 5. Milestone 20: evidence along the theory of change

### 5.1 Steps and links

- **On a step**, PoliSight places results by rule, through its indicator: effect measured, no effect detected, described only, not measured.
- **On a link**, a person places an accepted result, a passage of a document or a theme, and says one of three things: it supports the link, it goes against it, it does not settle it. One sentence says why. A reviewer accepts or rejects it, as for a result.
- **Other explanations** (`external_factors`, listed today and nothing more) receive evidence in the same way.

The state of a link follows by rule from what was accepted: **not examined**, **supported**, **contradicted**, **mixed**, **not settled**. There is no count, no average and no score. Each piece of evidence keeps its own degree of certainty, from the scale of phase 3.

What is refused:

- a result that is not credible, not accepted, or whose text has changed since: the evidence falls, as a text does today;
- "no effect detected" as evidence against a link: it only ever counts as "does not settle it";
- the same result on every link of a path. The page says that an effect at the end of a path says nothing of its middle.

### 5.2 What the reader sees

The drawing of the theory of change, with a line by state and its name written on it (never the colour alone). Then a table: each link, its assumption, its evidence, its state. First in the list are the links that nobody examined, because they show where to look next.

A sixth template, "How it works", answers a new type of question, `mechanism`. PoliSight writes it from rules, and its degree of certainty is **at most "With reservations"**: no design has estimated a link. A local model may word it under the checks that exist. The template always states: "This describes how well each step is documented. It does not measure an effect of the policy."

Closed wording, to be read by the author before it is final, in both languages:

| State | English | French |
|---|---|---|
| supported | "Documented by accepted evidence" | « Étayé par des éléments validés » |
| contradicted | "Accepted evidence goes against it" | « Des éléments validés vont à son encontre » |
| mixed | "Accepted evidence points both ways" | « Des éléments validés vont dans les deux sens » |
| not settled | "Examined, and not settled" | « Examiné, sans conclusion » |
| not examined | "Nobody has examined it" | « Personne ne l'a examiné » |

### 5.3 Where it is kept

`<run>/evaluation/theory.json`, a history that is only added to, like `reviews.json`. The pack does not change: `mechanism` is one more value of a closed list, and an external factor may have an identifier.

Accepted when: on `school_meals_rollout` and `clean_air_regulation`, each state appears in the application and in the report, in both languages; `pytest -m theory` shows that no sentence of the template passes the causal check as a claim of effect, and that evidence falls when its result changes.

---

## 6. Milestone 21: a review from another computer

### 6.1 The journey

1. The analyst chooses "Ask a colleague to review". The page lists what the file holds, and what it does not. PoliSight writes the file; **the analyst sends it**, by the means that their organisation allows.
2. The colleague, on their own PoliSight, chooses "Open a review request". The study opens as **received**: results, plan, advice, texts by question, evidence of section 5. No data, no name of a column of the source files, nothing to run.
3. They decide with the same pages and the same checklist, sign off, and save an answer.
4. The analyst opens the answer. PoliSight checks it, shows who decided what, and records the decisions after a yes.

A new round is a new file. The results that have not changed keep their decision.

### 6.2 What the file holds

A compressed folder of JSON and CSV, with a list of its files and their hashes: the released findings and tables, the locked plan and its deviations, the advice without its counts, the texts, the declared part of the study (policy, questions, indicators, theory of change, costs), the author of the analysis. No HTML, nothing that runs.

The scan for small cells runs when the file is written **and** when it is opened. A quote from a document is a released result: the page says that quotes travel, since an internal document may not.

Section 1.3 gives the change that this needs: the engine learns to open a study by its declarations alone. The reports after review are built on the analyst's computer, which has the tables, once the answer is there.

### 6.3 Who reviewed

Each installation makes a pair of keys at its first review, with a library that is already present (`cryptography`). An answer is signed. The analyst sees a short code and compares it with their colleague's, by telephone for example.

What this proves: the answer comes from that computer, for this file, and nobody changed it. **What it does not prove: that the colleague is independent, or is who they say they are.** The report says exactly what is known: "Reviewed by X, from another computer".

The mention "same person" today compares names. It would also compare keys: decisions signed by the analyst's own installation keep the mention, whatever the name.

### 6.4 What is refused

An answer to another file; results that changed after the file was written; a file with an entry that is not on its list, a wrong hash, a size over the limit or a newer version; an answer whose signature fails. Each refusal says which, and nothing is recorded.

On a server, nothing changes: reviewers have accounts there. The two entries of the menu exist on a personal computer only.

Accepted when: two installations in the browser test exchange a file and an answer, and the mention "same person" is gone from the report; `pytest -m exchange` covers each refusal, the content of the file against a closed list, and the scan.

---

## 7. Milestone 22: the tools that evaluators already use

### 7.1 Reading

Stata (`.dta`), SPSS (`.sav`), Excel 97 (`.xls`) and Parquet, in the browser and from a pack. Not OpenDocument: the library has no ready package and three licences to sort out, and LibreOffice saves as `.xlsx`.

- **Labels.** The name of a column in words is proposed as its description. Codes that have a label are replaced by it. As today, no value is shown before the columns that identify people are flagged, then only values that five rows share.
- **Missing values.** Values declared as missing in the file become missing in the study, and are counted by column in the journal.
- **Dates** follow the type of the file.
- Reading runs in a process of its own, with a limit of time and memory: a damaged file stops that process and not PoliSight.

### 7.2 Taking results away

- **Tables**: each table on screen as Excel or CSV, and all the tables of a run in one workbook. Its first sheet gives the study, the run, the date, whether the results are reviewed, the minimum cell and the number of withheld cells. Text is always written as text, never as a formula.
- **Charts**: SVG or PNG, made by the browser from the chart on screen, with no library.
- **A picture travels alone.** It carries its title, its source and its state inside the image. An effect carries its design and its interval. A result that nobody has accepted says "not reviewed", and one that failed its checks says "not credible".
- The same rights as on screen: a decision-maker takes accepted results only. Each download is in the audit log.

Accepted when: the same invented study, saved in each format, gives the same run as from CSV; the journal counts the declared missing values; `pytest -m disclosure` covers the workbook; a cell that starts with `=` opens as text.

---

## 8. Architecture

| Package | Content | Reads a file of units |
|---|---|---|
| `planning/` (new) | expected data, facts from declarations, size, data to ask for, protocol | no |
| `advisor/mde.py` | calculation from the correlations between periods, shared with `planning/` | as today |
| `evaluation/theory.py` (new) | evidence on steps and links, states | no |
| `readings/` | sixth template | no |
| `exchange/` (new) | review file, answer, keys, checks | no |
| `prep/ingest.py`, `builder/` | four more formats | as today |

New dependencies, milestone 22 only: pyreadstat (with narwhals), xlrd, fastparquet (with cramjam and fsspec). Together 28 MB once installed on Linux, before the check of their licences and of the Windows installer.

Database: version 4 (protocols, only added to), version 5 (keys of colleagues, origin of a study). Pack schema: version 2, unchanged. A pack that uses `mechanism` is refused by an older PoliSight.

None of these packages opens a connection. The language model receives nothing that it does not receive today.

---

## 9. Rules that would change

Approving this specification approves these changes to `CLAUDE.md`, made in the milestone named and not before.

| Rule today | Proposed | Milestone |
|---|---|---|
| (none) | "A figure worked out before the data is a projection: it states the source of each number entered and never appears among results" | 19 |
| "Impact, simulation and cost methods run only under a locked analysis plan" | unchanged, with: "A sealed protocol does not replace it" | 19 |
| "Feasibility of a design is decided by the advisor's decision table, never by the language model" | unchanged | |
| (none) | "Evidence on a link of the theory of change is never presented as a measure of effect, and its state is never a score" | 20 |
| "When the analyst and the reviewer are the same person, every report and the view of the study say so" | unchanged, with: "A review signed by the analyst's own installation counts as the same person" | 21 |
| "No data leaves the organisation's network" | unchanged, with: "A review file holds released results only, and PoliSight never sends it" | 21 |
| "Minimum cell size of five on every table, chart, export and LLM input" | unchanged: a download is an export | 22 |

---

## 10. Verification

New markers, all part of plain `pytest`:

- `planning`: facts from declarations against facts counted in the shipped packs, with the same verdicts; each calculation against simulated studies; no figure without its source; seal and amendment; a planned study never yields a finding.
- `theory`: states, refusals, wording, evidence that falls.
- `exchange`: closed content, scan, each refusal, same person by key.
- `formats`: the same study from each format; labels, missing values, dates, accents and Arabic; a damaged file.

Existing ones extended: `disclosure` (review file, workbook), `determinism` (protocol, "How it works", review file), `no_egress` (new pages), `guardrails` (sixth template), `personal` (keys), `packaging` (database versions 4 and 5).

Browser test, in English and French: plan, seal, add the data; place evidence and read the drawing; exchange between two installations; download a table and a chart.

The guides follow in both languages at each milestone. A seventh pack is not needed.

---

## 11. Milestones

Each ends with passing checks, a pull request and an update of `docs/PROGRESS.md`. Acceptance is at the end of sections 4 to 7.

| # | Milestone | Section | Needs |
|---|---|---|---|
| 19 | Plan an evaluation before the data; correction of the detectable effect | 4 | |
| 20 | Evidence along the theory of change | 5 | |
| 21 | Review from another computer | 6 | 20, whose evidence travels in the file |
| 22 | Formats, tables and charts | 7 | |

Milestone 22 depends on nothing and is the smallest: it can move anywhere.

---

## 12. Open questions

Work proceeds on the defaults unless told otherwise.

| # | Question | Proposed default |
|---|---|---|
| P1 | Order of the milestones? If two or three evaluators try `0.1.0` meanwhile, what stops them may change it | 19, 20, 21, 22, and a pause after 19 to look at what they said |
| P2 | Publish `0.1.0` before milestone 19 (section 3)? | Yes |
| P3 | The detectable effect that is too optimistic (section 1.2): correct it before `0.1.0`? | No: in milestone 19. It changes no result, and the guide now warns of it |
| P4 | Should PoliSight make the draw by lot itself, and give the list of those drawn? It would put a list of units in a file that leaves zone A | No. The protocol says how to draw so that anyone can check it |
| P5 | May a person write, and a reviewer accept, that the policy "plausibly contributed" to an outcome (contribution analysis)? Today's rules reserve such words for an impact design | No. The report shows the state of each link and leaves that sentence to the evaluator, in their own report |
| P6 | Is "at most with reservations" right for "How it works"? | Yes |
| P7 | A review from another computer: on a personal computer only? | Yes. A server has accounts |
| P8 | May quotes from documents travel in the review file? | Yes, listed on the page before the file is written, with a box to leave them out |
| P9 | Parquet: worth its 2.5 MB? | Yes, with the light library. Statistical offices publish in it |
| P10 | Who reads the wording of section 5.2 and the headings of the protocol? | The author, during milestones 19 and 20, as for the texts by question |

Not decided here: the exact list of headings of the protocol. Milestone 19 submits it to the author, since funders and ministries have their own.

---

## 13. Decisions taken during milestone 19

Planning before the data, and the correction of the detectable effect. No new library. Database: version 4.

| # | Topic | What was done | Why |
|---|---|---|---|
| M19-1 | Where a plan lives | In the draft of the study (`planning`), until its data arrive. The study pack holds nothing of it; each run keeps the sealed protocol (`evaluation/protocol.json`) | No run, no vault and no pack without a file (section 4.1) |
| M19-2 | Facts | From the declaration, by `planning/facts.py`. Typed by hand for four shipped packs, they give the same verdict and the same deciding row as the facts counted in the files, for every design | The table is not touched, except that each row whose remedy has a time says so |
| M19-3 | Weights of the estimator | The variance is that of the comparison that `group_time` makes: every period of every treated unit weighs the same, several dates of entry included | A formula for one date would not fit staggered entry |
| M19-4 | Drift, before the data | Two figures that an evaluator can find in an earlier file: how alike a unit is one period later, and many periods later | "A lasting part and a fading part" means nothing to most readers |
| M19-5 | Drift, with data | Read in the changes over one, two, three periods before the start. With two periods, nothing says how the outcome drifts beyond: read in the cautious way. With one record before, an upper bound | |
| M19-6 | Places that enter as a whole | When the policy enters by place and the file has a row by person, there is no figure until the number of places is given | Found on the picture made for the README: 3.1 days instead of 4.4 |
| M19-7 | Figures without a source | Not sent by the page, and refused by the engine | Principle 2 |
| M19-8 | A design against the table | The page offers only the designs that the table allows, and the seal is refused for another one | "Feasibility is decided by the advisor's decision table" |
| M19-9 | What a seal holds | The declarations, the verdicts, the sizes and the data to ask for, as they were. A sealed protocol reads the same whatever the table becomes | |
| M19-10 | A draft with a seal | Cannot be deleted. Once the study has its data, no protocol can be sealed for it | What changes then belongs in the analysis plan |
| M19-11 | Analysis plan | Starts from the analyses of the protocol when the study proposes none. It is still checked and locked | |
| M19-12 | Test of acceptance | The data that arrive are those of `reminder_letter_trial`, not of `training_jobseekers` | The second compares with a waiting list held in a separate pool, which cannot be declared in the browser |
| M19-13 | Headings of the protocol | Policy; questions and outcomes; how each question will be answered; other versions; size; data to collect; analyses; calendar; protection of data and people; what the study will not be able to conclude | **Submitted to the author** (question P10): `polisight/planning/wording.py` holds every word |

### 13.1 The corrected figure

Share of simulated studies in which the estimator finds the effect called detectable (expected: 0.80).
`python tools/planning_study.py --reps 2000`:

| Study | Lasting part | Left after one period | Smallest effect | Found, figures entered | Found, read in the data |
|---|---|---|---|---|---|
| one date, 4 + 4 periods | 0.5 | 0.0 | 0.313 | 0.80 | 0.80 |
| one date, 4 + 4 periods | 0.0 | 0.5 | 0.405 | 0.81 | 0.80 |
| one date, 4 + 4 periods | 0.0 | 0.8 | 0.305 | 0.80 | 0.79 |
| one date, 4 + 4 periods | 0.5 | 0.5 | 0.287 | 0.80 | 0.79 |
| one date, 4 + 4 periods | 0.3 | 0.9 | 0.191 | 0.80 | 0.79 |
| one date, 8 + 6 periods | 0.5 | 0.0 | 0.303 | 0.79 | 0.79 |
| one date, 8 + 6 periods | 0.0 | 0.5 | 0.408 | 0.80 | 0.80 |
| one date, 8 + 6 periods | 0.0 | 0.8 | 0.331 | 0.81 | 0.81 |
| one date, 8 + 6 periods | 0.5 | 0.5 | 0.289 | 0.79 | 0.80 |
| one date, 8 + 6 periods | 0.3 | 0.9 | 0.214 | 0.79 | 0.79 |
| three dates, 4 + 6 periods | 0.5 | 0.0 | 0.216 | 0.78 | 0.79 |
| three dates, 4 + 6 periods | 0.0 | 0.5 | 0.327 | 0.80 | 0.80 |
| three dates, 4 + 6 periods | 0.0 | 0.8 | 0.275 | 0.80 | 0.80 |
| three dates, 4 + 6 periods | 0.5 | 0.5 | 0.232 | 0.79 | 0.79 |
| three dates, 4 + 6 periods | 0.3 | 0.9 | 0.179 | 0.80 | 0.79 |
| one date, 2 + 4 periods | 0.5 | 0.0 | 0.313 | 0.79 | 0.95 |
| one date, 2 + 4 periods | 0.0 | 0.5 | 0.405 | 0.80 | 0.80 |
| one date, 2 + 4 periods | 0.0 | 0.8 | 0.305 | 0.79 | 0.79 |
| one date, 2 + 4 periods | 0.5 | 0.5 | 0.287 | 0.80 | 0.89 |
| one date, 2 + 4 periods | 0.3 | 0.9 | 0.191 | 0.80 | 0.81 |

The last study has two periods before the start: with data, the drift beyond is unknown, and the reading is cautious.

On the shipped packs (synthetic data, seed 5), smallest detectable effect in the unit of the outcome:

| Pack | Design | Before | Now |
|---|---|---|---|
| `clean_air_regulation` | difference in differences | 1.64 | 1.26 |
| `school_meals_rollout` | staggered entry | 0.52 | 0.29 |
| `training_jobseekers` | difference in differences, one record before | 0.32 | 0.45 (upper bound) |

The generators of these packs plant units that differ for good and hardly drift: the earlier figure was too cautious
there. On an outcome that drifts, it was too optimistic (section 1.2).

### 13.2 Not verified

- No evaluator has used these pages. The pause after this milestone is for that (question P1).
- The calculation takes the outcome to vary as much in every period and every group, and to fade at a steady pace.
- Whole groups followed over time: the correlation inside a group is taken to be the same for the change as for the level.

---

## 14. Decisions taken during milestone 20

Evidence along the theory of change. No new library, no change of the database.

| # | Topic | What was done | Why |
|---|---|---|---|
| M20-1 | What can be placed | An accepted result of any kind. A passage of a document or a theme becomes one first, as today: it is kept by an analyst and accepted by a reviewer | One rule for all: what is placed was already read by somebody. Section 5.1 listed three kinds |
| M20-2 | No model | The text of "How it works" is written by rules only. A local model is not offered for it | The closed list of words is the content. A model that writes it again would undo it, and "documented" is one word away from "caused". Section 5.2 allowed it |
| M20-3 | The reason | Written by the analyst, in one or two languages, 600 characters at most. It may state an effect only from a result that measures one; the design and the interval are then written after it | The rule on causal wording applies to the claim as displayed, whoever writes it |
| M20-4 | Every link of a path | Refused when the last link of a path would receive the same result as all the others. The same result on some of them is allowed | A document may speak of two steps |
| M20-5 | Who decides | An analyst places and withdraws, a reviewer accepts and rejects. On a personal computer the same person may do both: the page and the report say so | Same rule as for a result |
| M20-6 | Certainty | "Fragile" as long as one of the links asked about is not documented, or rests on fragile results only; "With reservations" otherwise | Question P6 |
| M20-7 | Steps | An effect accepted on the indicator of a step, on the whole population; or no effect detected; or a description; or nothing. By rule | |
| M20-8 | Drawing | A sign on the link and dashes, with a legend in words. The words do not fit on the link itself | Never the colour alone |
| M20-9 | Other studies | A study that asks no question on how the policy works, and where nothing was accepted, keeps the report that it had | |
| M20-10 | A new run | Starts without evidence: its results have other identifiers and may say something else | |
| M20-11 | Factors | Declared in the browser too. The page used to drop those of a study that had some when its theory was edited | Found while writing this milestone |
| M20-12 | An effect on a link | It may support a link or go against it only when the link goes from an input or an activity to the step whose indicator was measured. On any other link it can be placed without settling it, and nothing more | An addition to section 5.1. An effect at the end of a path is that of the whole policy: the first picture taken for the README showed one as proof of the last step, which is the error that this page must prevent |

Not verified: no evaluator has used it, and the closed list awaits the author's reading (question P10,
`docs/TEXTS_BY_QUESTION.md`).

---

## 15. Decisions taken during milestone 21

A review from another computer. No new library: `cryptography` was there for the vaults.

| # | Topic | What was done | Why |
|---|---|---|---|
| M21-1 | A table that stays | `data_quality_audit` is not in the file. The page of the analyst keeps it | It names the columns of the source files. Section 6.2 said "released tables" |
| M21-2 | Names of variables | Those that the plan and the results use travel. Those of the source files do not. The page and the guide say so | A reviewer cannot judge an adjustment without knowing on what. With a study made in the browser, the two names can look alike |
| M21-3 | Matrix of questions | Worked out where the data are, and put in the file without datasets nor variables | A received study has no data to judge |
| M21-4 | Drafts on a whole study | Not in the file: the texts by question are | They rest on evidence packs that stay with the run |
| M21-5 | A received study | A closed list of requests. Any other is refused, routes to come included. A test tries each route of the application | "Nothing to run", without a check to remember in each new route |
| M21-6 | All or nothing | A decision on a result that changed refuses the whole answer. Evidence withdrawn, or a text written again, is left out and named | A reviewer's work on fifteen results is not lost for one piece of evidence |
| M21-7 | Same person | By name, and by key for an answer. When two people have the same name on two computers, the mention stays: the page asks for the name that the report will show | PoliSight cannot tell them apart, and prefers to say too much |
| M21-8 | A second account | On one computer, an account with another name counts as another person, as before. Its decisions are not signed | Unchanged since phase 3. The rule on keys applies to answers |
| M21-9 | The code | Sixteen letters and digits, 80 bits of the hash of the key. Once an answer is recorded, the key is kept: the page says that the same computer answered before | Short enough for the telephone |
| M21-10 | Quotes left out | The results that quote a document leave with their evidence and the texts of their questions. The review is then signed off only when somebody has decided on them too | Question P8 |
| M21-11 | The request | Its parts are hashed but it is not signed | It decides nothing. What matters is that the answer names the file it answers |
| M21-12 | A new round | A new study on the reviewer's side. Their decisions on results that did not change are carried over, and are not answered twice | Each file is complete by itself |

Not verified: two real computers, two people, and the means of sending of an organisation. A mail server may refuse a
`.zip` file.

---

## 16. Decisions taken during milestone 22

The tools that evaluators already use. Three optional libraries, no change of the database.

| # | Topic | What was done | Why |
|---|---|---|---|
| M22-1 | Stata | Read by pyreadstat, like SPSS, and not by pandas | One way for labels and declared missing values. pandas gives neither the letters `.a` to `.z` nor which label belongs to which column without its private parts |
| M22-2 | A process of its own | For Stata, SPSS and Parquet, whose readers are compiled code. 300 seconds and 4 GB at most. It gives back what a CSV file would hold, over a pipe: no copy of the data is written | From there on nothing knows which tool wrote the file, so that the run is the same. Excel 97 is read like `.xlsx`: its reader is written in Python and fails without harm |
| M22-3 | Codes with a label | Replaced when at least half of the values present have a label. Otherwise the numbers stay, and the page asks whether these codes are missing values. Two codes with the same label stay apart | An age of 98 labelled "refused" is a danger that few files declare |
| M22-4 | Periods | `%tm`, `%tq`, `MOYR` and `QYR` become 2021-03 and 2021-Q1 | Read as they are stored, they are numbers of months since 1960 |
| M22-5 | Parquet | With fastparquet, as decided (question P9). Tried on files that the most common tool, pyarrow, wrote in fourteen ways: every column was exact but two kinds, refused. Yes and no with empty cells cannot be read, nor two rare encodings. Such a column is named | It never gave a wrong value in these trials. As a guard, each column is compared with the counts and the bounds that its writer left in the file. A library that reads everything adds 16 MB (DuckDB) or 30 MB (pyarrow) to an installer of 75: the author's decision |
| M22-6 | Optional | Extra `formats`. The installer, the container and the lock files hold it. Without it, the message names the library | As for PDF documents |
| M22-7 | Workbook | A sheet with the results is added to what section 7.2 asked: what each one says, its status, what must be read with it | Tables without their results are read alone |
| M22-8 | CSV | A text that begins with `=`, `+`, `-` or `@` receives an apostrophe. In Excel it is typed as a text | A CSV file has no types |
| M22-9 | Names of files | They say `reviewed` or `not_reviewed` | A file travels without its page |
| M22-10 | Pictures | Always in the light colours, three times the size of the screen. The drawing of an interval is taken away too | They go on paper, and it is the picture of an effect that people paste |
| M22-11 | Received studies | Tables and pictures can be taken from a study received for review (milestone 21) | The same rights as on screen |
| M22-12 | One page for each run | The page of a run starts empty. It used to show the one before until the new one was loaded | The checks of the pull request found it on a slower machine: for a fraction of a second, the picture of a result carried the name of the study before. A test now delays that name on purpose |

Not verified: no file from a real statistical office was read. The author's own files of Stata or SPSS would be the best
trial, on their own computer.
