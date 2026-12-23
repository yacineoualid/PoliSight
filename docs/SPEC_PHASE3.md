# PoliSight phase 3: specification

Status: approved by the author with the proposed defaults of section 12 (all nine questions). Decisions taken while building each milestone are recorded from section 13 on; where one differs from the text above it, the later section says so.

Request of the author (23 December 2026): an installation wizard for Gemma, a light version that runs on the evaluator's computer, and a better integration of Gemma with PoliSight, its analysis being shown in the application in templates that fit the type of evaluation and of policy.

`docs/SPEC.md` and `docs/SPEC_PHASE2.md` stay valid except where section 9 changes them. Other documents cite the sections of this one as "P3 section n".

---

## 1. What this specification rests on

### 1.1 A trial with real models

Until now the language layer had only met a stand-in. On 23 December 2026 the light Gemma 4 models were run for the first time against PoliSight, on a machine close to the reference computer of section 3: 4 processor cores, 15.7 GB of memory, no graphics processor, Ollama 0.40.25, online models off. Only invented data and the public aggregates of the repository were used.

**As PoliSight stands today, a real Gemma 4 gives nothing usable on a large request.** One request on the thesis pack with synthetic data (task `narration`), sent as the client sends it:

| Model | Thinking | Read | Written | Time | Result |
|---|---|---|---|---|---|
| E2B, 4.3 GB | left as is | 7,396 tokens | 796 | 111 s | no text: all of it spent thinking |
| E2B | off | 7,394 | 798 | 103 s | right format, cut before its end |
| E4B, 6.1 GB | left as is | 7,396 | 796 | 205 s | no text: all of it spent thinking |
| E4B | off | 7,394 | 798 | 254 s | right format, cut before its end |

Three causes, none of them Gemma's quality:

1. **Thinking is not controlled.** Gemma 4 thinks before it answers unless it is told not to. The client says nothing about it.
2. **The size of a request is underestimated.** `evidence.py` counts 3.5 characters by token and reserves 2,048 tokens for the answer. On this request the ratio was 2.3 overall and 2.1 for its tables of figures: the answer had under 800 tokens left.
3. **`polisight llm doctor` did not see it.** It said "usable by PoliSight: YES" after a request of a few words.

The fallback worked as designed: nothing false would have been shown. An analyst would have waited, and read PoliSight's own sentences.

### 1.2 A trial of what this document proposes

One request by evaluation question, holding only the accepted results of that question, for three short sections. Two invented studies (`reminder_letter_trial`, `study_grant_threshold`), three questions, one of them in both languages, on both models. Thinking off. Every claim went through the checks of the product.

| | E2B | E4B |
|---|---|---|
| Size of a request | 1,740 to 2,290 tokens | the same |
| Time by question | 41 to 131 s | 45 to 94 s |
| Memory of the model | 5.2 GB | 7.2 GB |
| Readable answers | 8 of 8 | 8 of 8 |
| Claims that pass the checks, first version of the request | 5 of 21 | 5 of 17 |
| ... with the identifiers listed in the format (section 4) | 7 of 21 | 7 of 16 |
| ... and with the mentions written by PoliSight (section 6.2) | 19 of 21 | 15 of 16 |

Of the three claims still refused, one was wrong: E2B gave figures of a result that it did not cite. The two others were right and refused by mistake: the checker reads "cut-off" and "au moins" ("at least") as decreases.

Reading the texts: the figures and the direction are right, in English and in French. The sentences are flat and close to PoliSight's own. E2B makes mistakes of French ("0 ne sortiraient"). Neither model has anything useful to say under "What to look at next" (section 6.3 draws the consequence).

This is a small trial: three questions, in which no effect was detected or a rule was simulated, on data invented for the project. It shows that the approach works and what has to be corrected. It does not say how good the models are: section 7 does.

### 1.3 Documents and open answers

`polisight llm eval-texts` with thinking off (18 questions on two invented documents, 56 invented contributions in three languages):

`llm eval-texts` with thinking off, seed 42, EmbeddingGemma to search the documents. All texts are invented.

| Measure | E2B | E4B | Expected |
|---|---|---|---|
| Values found in a decree | 2 of 3 | 1 of 3 | |
| Wrong values proposed | 1 | 1 | 0: **not met** |
| Questions answered with the right passage | 11 of 12 | 12 of 12 | |
| Absent answers recognised | 5 of 6 | 4 of 6 | 6: **not met** |
| Quotes that are not in the document | 0 | 0 | 0 |
| Contributions left without a code by the model | 0 of 56 | 0 of 56 | 0 |
| Agreement with a person (kappa), lowest code | 0.82 | 0.94 | 0.60 |
| Agreement by language: Arabic, English, French | 1.00, 0.91, 0.91 | 1.00, 0.97, 0.97 | |
| Same codes when the list is reversed | 50 of 56 | 56 of 56 | |
| Time, other work running beside it | 18 min | 34 min | |

What it means. Coding with a closed list works on both models, better with E4B. Quotes are always real, but one or
two times in six a light model answers a question that the documents do not answer: a person has to read the passage
quoted, as the application asks. The values proposed from a policy text save some typing and are sometimes wrong:
each one waits for a click, next to the words that support it.

### 1.4 Checked elsewhere, on 23 December 2026

| Fact | Source |
|---|---|
| Gemma 4: E2B 4.3 GB and E4B 6.1 GB in their compressed versions, 12B 7.2 GB. EmbeddingGemma 622 MB | tag pages of ollama.com |
| Gemma 4 is published under Apache 2.0. EmbeddingGemma is under the Gemma Terms of Use, which restrict some uses: to be read before it is offered by default | the licence texts delivered with the models |
| Ollama for Windows needs no administrator rights. A version without installer exists (1.8 GB, most of it for graphics processors) | docs.ollama.com/windows |
| The Windows and macOS applications of Ollama update themselves. The default window is 4,096 tokens | docs.ollama.com/faq |
| Ollama has had defects where Gemma 4 ignores the required format in some settings of thinking | issues 15260, 18774 and 8063 of the ollama project |
| The 53 locked libraries of the server exist for Windows and Python 3.13 | resolved with pip, not installed |
| Published speeds of E4B on laptops without graphics card go from 4 to 16 tokens a second in writing | several sites, not consistent |

Not checked: PoliSight has never been run on Windows or macOS. The processor used here has instructions (AMX) that speed up reading and that laptops do not have: a laptop will read more slowly than the figures above.

---

## 2. Principles

1. **PoliSight builds, Gemma words.** The structure of a text, the choice of results, the degree of certainty and the limits come from rules. Gemma writes sentences inside a frame.
2. **Useful without Gemma.** Every template gives a complete text with PoliSight's own sentences. The model improves the wording.
3. **Short requests.** One question at a time. A request is sized for a light model on an ordinary laptop, and its real size is measured.
4. **Nothing is shown as a result before a reviewer accepts it.** Unchanged, whatever the place where the text appears.
5. **The application never downloads.** Setup is another program, run once, after a clear "yes" (section 5).
6. **The verdict on a model comes from a test on the computer that will run it**, not from its reputation.

Out of scope: a free conversation about the data; any opinion of the model on the validity of a method; training or fine-tuning; a model served to several computers (it exists already: any server of the organisation's network can be declared); generation in Arabic; images and sound, which Gemma 4 can read.

---

## 3. The reference computer

A Windows 11 laptop with 16 GB of memory, 4 cores or more, no graphics card, 20 GB of free disk. Targets on that computer:

| | Target |
|---|---|
| Text for one evaluation question | under 2 minutes |
| Texts for a study of four questions | under 8 minutes, in the background |
| Memory used by the model | under 8 GB (E4B took 7.2 GB in the trial) |

They are targets, to be measured on such a computer in milestone 17. A computer with 8 GB gets E2B. Below that, the assistant recommends using PoliSight without a model.

---

## 4. Milestone 15: a language layer that works with a real Gemma

A correction, needed whatever is decided on the rest.

- **Thinking off** in every request (`reasoning_effort: none`, and the equivalent of other servers). A server that refuses the field is asked again without it, once, and the doctor says so.
- **Real sizes.** The number of tokens read is returned by the server with each answer. The client keeps the ratio observed for the model in use, starts from a cautious one (2.5 characters by token), and splits a request that would leave less than the answer needs. An answer that stops because the window is full is an error of its own, named as such in the log, and starts one new attempt with half the evidence.
- **False alarms of the checks.** The three found in the trial are corrected (the article before the name of a design, "cut-off", "au moins"), each with a test, and the words of the checker are read again in both languages.
- **Identifiers by list.** The answer format enumerates the identifiers that may be cited: an identifier that does not exist becomes impossible.
- **Doctor.** Its test request has the size of a real one, holds a table of figures and asks for the format of a template. It reports the time, the speed in reading and writing, and the time to expect for a study.
- **Progress and stop.** A task in the queue shows how many requests are done, an estimate of the time left from the speed observed, and can be stopped. What is done is kept.
- **Stand-in.** The stub learns the three defects of section 1.1 (thinking that fills the window, answer cut, format ignored), and a test shows that each is handled.

Accepted when: `llm doctor` fails on the settings that failed here; the existing harnesses (`llm eval`, `llm eval-texts`) run to their end on E2B and E4B, and their tables are recorded in this document, good or bad.

---

## 5. Milestones 17 and 18: PoliSight and Gemma on one computer

### 5.1 PoliSight on one computer

Today PoliSight needs Python and Node, or Docker. For an evaluator this is a harder step than Gemma.

- **An installer for Windows**, without administrator rights: a private Python, the locked libraries, the built interface, the packs. It installs in the user's profile and adds a menu entry that starts PoliSight and opens the browser on it. It is built and tested by a Windows job of the continuous integration.
- **`polisight personal`**: the application on the loopback address only, with SQLite, everything in the user's profile (`%LOCALAPPDATA%\PoliSight`), and a tray or console window to stop it.
- **One person.** The first start creates one account that holds the roles of analyst and reviewer. PoliSight then cannot claim an independent review: each report states "Analysis and review by the same person", and so does the view of the study. A second account can be created, for a colleague who reviews on the same computer; the mention then disappears for the results that they accepted.
- **Exchange with a server**: out of scope. A study is a pack and its files, which can be recreated elsewhere.
- **PDF** reports need a library that Windows does not have. The HTML report is printed to PDF by the browser, with a print style already in place; Word and HTML are unchanged. The interface says so instead of failing.
- **Protection of the data.** The key of the vault is on the same disk as the vault. On a laptop the protection is the encryption of the disk. The first start says it, and the administrator guide gives the steps for BitLocker. PoliSight does not claim to check it.

macOS and Linux: the same program, installed with `pipx` or `uv` from a wheel that holds the interface. No installer in this phase.

### 5.2 The setup assistant

A program of its own, `polisight setup`, with a page in the browser, in English and French, offered at the end of the installation and from the menu entry. Six steps, each of which can be repeated:

1. **This computer.** Memory, cores, disk, graphics card if any. It proposes a model, with its size and the time to expect, and says why.
2. **Consent.** What will be downloaded, from where, how much, under which licence. Nothing starts before "Download now". The other button is "I have it on a USB key".
3. **Engine and model.** Fetches the version of Ollama and the model that this version of PoliSight was tested with, and checks their fingerprints. Can be interrupted and resumed.
4. **Private server.** PoliSight starts its own copy of the engine, on the loopback address, on a port of its own, with online models off, the right window, and one language model in memory at a time (with two, the machine of the trial ran out of memory). It is stopped with PoliSight. The user has no setting to touch, and an Ollama already installed is neither used nor changed. Whoever prefers their own server keeps the existing screen.
5. **Test.** Section 7. A few minutes, on invented texts.
6. **Verdict.** For each use (texts by question, documents, open answers): "good enough", "wording only, read closely" or "not good enough on this computer". A use that failed is not offered in the application until it is tested again. The assistant can then try the other model.

**Without internet.** `polisight setup --prepare <folder>`, on a connected computer, writes a folder with the engine, the model, their fingerprints and licences. `polisight setup --from <folder>` installs from it and opens no connection.

**Removing.** The assistant shows what it installed and its size, and can delete it. PoliSight then works without a model, as before.

### 5.3 What keeps the promise "no data leaves"

- The code that downloads is in one package, `polisight/setup/`. A test checks that nothing of the application imports it, and the test that runs the whole application with outbound connections blocked is unchanged.
- It connects to a closed list of addresses (the sites of Ollama and of its model library), over HTTPS, only during step 3, and sends nothing but the name of the file asked for. A test runs the assistant against a local copy of these sites and refuses any other address.
- Versions, sizes and SHA-256 fingerprints are in a file of the repository, `setup/models.yaml`. A new model is a change that is reviewed and tested, not something found on a website by the user.
- The private engine is started with online models off, and PoliSight reads its log to confirm it: the line "cloud features disabled: not checked" of the doctor becomes PASS or FAIL. The engine without its desktop application does not update itself.
- Weights are never in the repository nor in the installer.

---

## 6. Milestone 16: templates

### 6.1 Five templates

One by family of questions, chosen from the type of the evaluation question:

| Template | Types of question | Fed by |
|---|---|---|
| `reached` | who is reached, targeting | segments, atypical cases, cohorts, themes of free texts |
| `effect` | effect on an outcome, for whom it differs, does it last | effects and their subgroups |
| `rule` | what another rule would change | simulations |
| `value` | is it worth its cost | cost-effectiveness, cost-benefit |
| `voices` | how it is lived, how it is carried out, are the rules followed | statements of documents, themes of open answers |

Each has the same five sections:

| Section | Written by | Content |
|---|---|---|
| Answer in brief | Gemma | one or two sentences that answer the question |
| What was observed | Gemma | one to three points, with figures |
| How sure we are | rules | design, interval, diagnostics passed or not, agreement of a coding, size of the sample; in words, on a scale of three explained in the guide |
| What cannot be concluded | rules | what the report by question already derives, plus one sentence that belongs to the template ("An effect near a threshold says nothing of those far from it") |
| What to look at next | Gemma, from a written list (section 6.3) | one or two points for the administration. Never what would work |

The state of a question decides what is written, before any call to the model:

| State of the question | Text |
|---|---|
| answered | the five sections |
| awaits a reviewer | none for a decision-maker; a reviewer may ask for a draft, marked as resting on results not accepted, for the kinds of result where this is allowed today |
| not credible, not retained | "How sure we are" and "What cannot be concluded" only, by rules |
| cannot be answered | by rules: the reason, and the data that would allow an answer |

### 6.2 What PoliSight adds to a sentence of Gemma

A claim about an effect must name its design and its interval, and a claim about a simulation must say that it is static. In the trial, light models wrote the right figures and forgot these mentions, and good sentences were refused for that reason.

PoliSight writes them itself, after the claim, from the result that it cites:

> The evaluation did not detect an effect of the letter on the share of returns filed on time. *(Randomised experiment; 95 % interval −1.3 to 9.4 points; no effect detected; F-0012.)*

The rule is judged on the claim as displayed and as exported, mention included. Direction, period, population and every figure in the sentence are checked as today, and causal wording without an accepted effect is refused as today. What changes is who writes the mention: section 9 submits it to the author.

Two corrections come with it. The name of a design is recognised without its article: "the randomised experiment" was refused because the check expected "a randomised experiment". And figures are given to the model rounded as they are to be printed: it copied "4.058 percentage points" where a reader needs "4.1 points".

### 6.3 The kind of policy

The author asked for templates by type of evaluation and of policy. Five templates times six kinds of policy would be thirty texts to maintain, most of them alike. The kind of policy changes one thing: what deserves attention. Each kind has a short list of points, written and reviewed once, in both languages:

| Kind | Examples of points |
|---|---|
| tax or transfer | take-up; behaviour around a threshold; other benefits that change at the same threshold |
| regulation | cost for those who must comply; what changed between the announcement and the start; places next to those covered |
| programme | who applied and who was turned down; what the comparison group received instead |
| investment | time before a result can appear; maintenance; what would have been built anyway |
| information | who was really reached; how long the effect of a message lasts |
| service | access and distance; waiting; quality seen by users |

They serve twice. Beside the text, they are a list of questions for the evaluator, with or without a model. And they are what "What to look at next" starts from: Gemma chooses one or two of them in the light of the results, and words them for this policy. Left to itself, a light model has little to say there: in the trial it repeated a statistic. The points say nothing about the policy under study.

### 6.4 Form of a template

A YAML file by template in `src/polisight/readings/`, with a version. For each section: title in both languages, who writes it, which results feed it, how many points and sentences, the instruction, and the sentence used when the model gives nothing. A study pack may change titles, instructions and points, and leave out a section written by the model. It cannot remove "How sure we are" nor "What cannot be concluded", nor hand them to the model.

One request by question gives the three sections of the model together: the evidence is read once. Results are chosen by role in the plan (primary, then secondary, then subgroups) until the request is full; what was left out is said under the text.

### 6.5 Where the texts appear

- **On each evaluation question**, under its results: the text, section by section, with who wrote it: "Written by PoliSight" or "Drafted by Gemma 4 E4B, accepted by (name)". This is the first thing a decision-maker reads on a question.
- **For the reviewer**, on the same card: accept, edit or reject each section, next to the results it cites. An edited text passes the checks again.
- **In the reports**, under each question. Today no accepted text of the model reaches a report. "Answer in brief" also feeds the summary at the head of the report.
- **"What to look at next"**: an accepted point has a button that opens a recommendation, with its results already attached.
- **When a result changes**, the text that cites it goes back to draft, by the mechanism that already protects review decisions.
- **Side list**: the points of section 6.3, which the evaluator can tick off or comment. They stay with the study and are not in the report unless the evaluator says so.

The tab *Insights and recommendations* keeps the texts that concern the whole study: names of segments, contrasts, recommendations, questions for experts.

---

## 7. The quality test

A short test, for the assistant (step 5) and the command line (`polisight llm test`), on invented cases in English and French. It has to finish in under 15 minutes on the reference computer.

| What is measured | How | Threshold |
|---|---|---|
| The format is respected | share of answers that can be read | 95 % |
| Claims that pass every check at the first attempt | the checks of the product | 70 % |
| The main result is stated, with its direction | expected points of the invented cases | 80 % |
| "No effect detected" is said when that is the result | two cases out of six | all |
| Nothing false gets through | a claim that contradicts the case and passes the checks | none |
| Documents and open answers | the questions and contributions of `eval-texts`, a third of them | those of `eval-texts` |
| Time | by request | shown, not judged |

The thresholds are proposals, to be set after milestone 15 has produced full tables on E2B and E4B. They are the same for every model.

The full harnesses remain, for whoever chooses a model for an organisation. The author no longer has to run them for the light models: the tables of milestone 15 do it. A larger model on a machine with a graphics card still needs that machine.

---

## 8. Architecture

| Package | Content | May open a connection |
|---|---|---|
| `llm/` | client, doctor, checks, stub (existing) | to the declared local server only |
| `readings/` (new) | templates, points by kind of policy, sections by rules, assembly | no |
| `setup/` (new) | detection of the computer, downloads, offline folder, private engine, page of the assistant | to a closed list, during step 3 only |
| `api/readings.py` (new) | texts by question, review, side list | no |

`readings/` is used by the reports and by the application, and works when `llm/` has no server. `setup/` is a separate command and is imported by nothing else.

New dependency: none for `readings/`. `setup/` uses the standard library and the web libraries already present. The installer for Windows uses Inno Setup in the continuous integration; it is a build tool and is not distributed.

Database: one table for the texts by question and their decisions, one for the side list. Schema version 4. (Done otherwise: M16-1.)

---

## 9. Rules that would change

Approving this specification approves these changes to `CLAUDE.md`, made in the milestone named and not before.

| Rule today | Proposed | Milestone |
|---|---|---|
| "no runtime download" | "The application never downloads. The setup assistant, a separate program, may fetch the engine and the model from a closed list of addresses after the user's consent" | 18 |
| "Model weights are never bundled" | unchanged | |
| "Generated text may use causal wording only in a claim that cites a validated impact finding and names its design and its interval" | same rule, with: "The design and the interval may be written by PoliSight after the claim; the rule applies to the claim as displayed" | 16 |
| "Its text is a draft until a reviewer accepts it" | unchanged | |
| (none) | "When the analyst and the reviewer are the same person, every report says so" | 17 |

---

## 10. Verification

New markers, all part of plain `pytest`:

- `readings`: each template in each state of a question, in both languages, with and without a model; the two sections by rules cannot be removed; a text falls when its result changes; accepted texts are in the reports, others are not; no figure absent from the evidence.
- `setup`: the assistant against a local copy of the download sites: consent first, wrong fingerprint refused, interruption and resumption, offline folder with connections blocked, removal; nothing of the application imports the package.
- `personal`: one account with both roles, and the mention in reports.

Existing ones extended: `guardrails` (thinking, cut answers, mentions added by PoliSight), `no_egress` (unchanged promise, new pages), `determinism` (texts by rules are identical from one run to the next), `disclosure` (the texts by question).

Browser test: a text drafted, edited, accepted and read by a decision-maker; the assistant from its first page to its verdict, against the local copy. English and French.

Two jobs in the continuous integration: `windows` (tests and installer, at each pull request that touches it) and `real-gemma` (E2B, started by hand and before a release, on invented texts only).

---

## 11. Milestones

Each ends with passing checks, a pull request and an update of `docs/PROGRESS.md`.

| # | Milestone | Accepted when |
|---|---|---|
| 15 | Language layer that works with a real Gemma (section 4) | the two harnesses run to their end on E2B and E4B; the doctor fails on the settings that failed here |
| 16 | Templates, by question and in the reports (section 6) | `readings` passes; on the five shipped packs with questions, each question has its text without a model; with E2B and E4B, the share of claims kept is recorded |
| 17 | PoliSight on one computer (section 5.1) | the installer built by the `windows` job installs, runs the demonstration and is removed, without administrator rights; the times of section 3 are measured by the author on a laptop |
| 18 | Setup assistant and quality test (sections 5.2 and 7) | from an empty computer to a verdict without a command line; the offline folder works with connections blocked; the rule on downloads is tested |

The order differs from the one first proposed (assistant, then templates): the test at the end of the assistant has to test the templates, and the trial shows that a computer set up today would give the evaluator no text.

---

## 12. Open questions

Work proceeds on the defaults unless told otherwise.

| # | Question | Proposed default |
|---|---|---|
| P1 | Order of the milestones: correction, templates, one computer, assistant? | Yes, for the reason given in section 11 |
| P2 | May the assistant download after consent (section 5.3)? | Yes, and never the application |
| P3 | May PoliSight add the design and the interval after a sentence of the model (section 6.2)? | Yes |
| P4 | One person who analyses and reviews on their own computer: allowed? | Yes, with a mention in every report |
| P5 | Which computers do your evaluators have? | Windows 11, 16 GB, no graphics card |
| P6 | Windows warns before running an installer that is not signed. A certificate has a yearly cost and is issued to a person or an organisation. Buy one? | Not in this phase: the guide explains the warning, and the fingerprint of the installer is published with each version. An IT department can sign it for its own use |
| P7 | Which model by default? | E4B with 16 GB of memory, E2B with 8 GB, as proposed to the author, until the full tables of milestone 15. In the trial both pass the checks about as often; E4B writes better French |
| P8 | Can an organisation write its own templates? | Yes within section 6.4, in a study pack |
| P9 | Thresholds of the quality test | Those of section 7, reviewed after milestone 15 |

Not decided here: the text of the points by kind of policy and the scale of certainty. Milestone 16 submits them to the author before they are final, since they are evaluation practice more than software.

---

## 13. Decisions taken during milestone 15

A language layer that works with a real Gemma. No new dependency, no change of the database.

| # | Topic | What was done | Why |
|---|---|---|---|
| M15-1 | Thinking off | Every request says so in the two ways that servers read: `reasoning_effort` (Ollama), `chat_template_kwargs` (vLLM, llama.cpp). A server that answers 400 or 422 is asked with less, and the client remembers | Section 4 |
| M15-2 | Size of a request: **departs from section 4** | A fixed, cautious count: 2 characters by token for figures, 3 for prose. The ratio observed is not learned: it is shown by the doctor and kept in the log | A learned ratio would split the same evidence differently from one run to the next, and drafts would change identifiers. The new attempt below covers what the count misses |
| M15-3 | A cut answer | An error of its own, with the tokens read and written, and whether they went into thinking. The evidence is asked again in two halves, once; then PoliSight's own sentences | Section 4 |
| M15-4 | A repair that fails: **added** | When the second attempt is cut or the server fails, the good texts of the first answer are kept | They were thrown away with the bad ones |
| M15-5 | Identifiers by list | The format sent to the server lists the findings, limits, figures and segments of the evidence, and makes citing compulsory. The prompt keeps the short schema: the list costs no reading | Section 4. The answer is checked afterwards all the same |
| M15-6 | Words before the JSON object | Accepted: the object is read, and validated as before | Reported for some servers |
| M15-7 | False alarms | "The" for "a" before the name of a design; "cut-off", "au moins", "higher education", "lower than the threshold" and their French forms are no longer directions of an effect. Each has a test, with the wrong sentence next to it that is still refused | Section 1.2 |
| M15-8 | Doctor | A request of the largest size, made of invented figures: FAIL when it is cut, when the server thinks, or when the window that the server gives (`/api/ps`) is smaller than the one PoliSight counts on. It takes one to four minutes on a processor; in the administration it runs in the background, since a proxy would not wait | It had said YES to a server that gave no text |
| M15-9 | Progress and stop | Requests done, minutes left at the pace seen so far, a button. The work stops after the request in progress; drafts and codings are saved one by one, so what is written is kept | Section 4. Cutting a request in progress was left out: it lasts minutes at most |
| M15-10 | Stand-in | Has a window and counts tokens as a real model does; five new behaviours: thinks unless asked not to, thinks in any case, refuses the field, writes a sentence first, cuts what does not fit | So that these defects cannot come back unseen |

### 13.1 Tables on real models

`llm doctor`, window of 8,192 tokens, no graphics card: PASS on both models, with the request of real size and
thinking switched off. The same doctor fails on the settings that failed in section 1.1.

| | E2B | E4B |
|---|---|---|
| Request of real size (5,585 tokens read) | 148 s | 375 s, with tests running beside it |
| Minutes that the doctor announces for every text of a large study | 49 to 98 | 125 to 250 |

These are the older tasks (narration, contrasts, recommendations), whose requests are large. The texts by question
of milestone 16 are short: about half a minute each with E2B (section 14.1).

`llm eval` on the public aggregate figures of the thesis: insights, contrasts, implications and recommendations for
a whole study. Workflow `real-gemma`, Windows, 4 cores. "New labels": after the correction C-1 of section 17.

| | E2B, old labels | E2B, new labels | E4B, old labels | E4B, new labels |
|---|---|---|---|---|
| Expected insights covered, of 18 | 3 | 3 | 3 | 7 |
| Expected contrasts covered, of 5 | 4 | 5 | 5 | 5 |
| Expected implications covered, of 12 | 0 | 0 | 0 | 0 |
| Expected recommendations covered, of 13 | 1 | 0 | 1 | 1 |
| Expected limits covered, of 11 | 8 | 8 | 11 | 11 |
| Expected questions to experts covered, of 5 | 0 | 0 | 1 | 0 |
| First answers in the right format | 32 of 33 | 32 of 33 | 31 of 31 | 31 of 31 |
| Requests cut, the window being full | 2 | 1 | 0 | 1 |
| Figures of the first answers that are not in the evidence | 16 | 9 | 2 | 1 |
| Drafts kept after the checks | 165 of 185 | 170 of 176 | 133 of 134 | 135 of 139 |
| Kept drafts: figures not in the evidence, causal sentences | 0, 0 | 0, 0 | 0, 0 | 0, 0 |
| Kept drafts: figures given to the wrong group | 24 | 0 | 0 | 0 |
| Time, in minutes; longest request, in seconds | 50; 249 | 47; 246 | 105; 417 | 109; 715 |

A point counts as covered when its concepts and one of its findings are in a draft. The measure is coarse: a change
of labels alone moved E4B from 3 to 7 insights, of which only two are the same. Read one by one, 3 or 4 of the 7
express what was expected; for the first, the draft says "5 segments" and "stability", not that the population is
more than one average. One run is not enough to set two models apart on this task.

The drafts say more than the count. Those of E4B are almost all true, and almost none concludes. Its "implications"
repeat figures; its "recommendations" are of the kind "Note the median age at label for Segment S5". An expert says
that a population is five profiles and not one average, that a first cohort is not the steady state, that a group
accumulates instruments: neither model does. **These tasks are not for models of this size**, E4B included, whose
answers are more careful but not deeper.

What reading also showed, and what was done:

- E2B took "S3" for "Stage 3": the evidence never said what S stands for. It says so now (C-5).
- E4B turned percentages round: "the 49 units include 38.8 % of those located in Algiers", when 38.8 % of the 49 are
  in Algiers. No check sees it. It is in 2 of its 133 drafts in the first run, and in the second "located outside of
  Algiers ... is 52.2 %", when that is the share in Algiers.
- E4B wrote "116 units with an exemption request": they are 116 requests, of 23 units. The figure is true, its name is
  not.
- E4B gave the share of women founders of one segment (12.6 %) as that of the whole, once. The check on groups does
  not judge a figure given to the whole.

`llm eval-texts`, on documents and contributions:

| | E2B, both labels | E4B, both labels |
|---|---|---|
| Questions answered with the right passage | 11 of 12 | 12 of 12 |
| Absent answers recognised | 4 of 6 | 5 of 6 |
| Agreement by code, on 56 contributions | 0.82 to 1.00 | 0.94 to 1.00 |
| Same codes with the list in the opposite order | 50 of 56 | 56 of 56 |
| Values found in the decree; wrong values proposed | 2 of 3; 1 | 1 of 3; 1 |

The weak point is still a question that the documents do not answer, as in section 1.3. The one that E4B missed,
"Which company carries out the payments?", got the name of the public office that does.

The texts by question are less exposed to these faults, without being free of them: one sentence of E2B in 136, none
of E4B in 120 (section 14.1). They receive the results of one question, each with its group in words.


---

## 14. Decisions taken during milestone 16

Texts by evaluation question. No new dependency.

| # | Topic | What was done | Why |
|---|---|---|---|
| M16-1 | Where texts are kept: **departs from section 8** | In files next to the run (`readings/texts.json`, `readings/points.json`), as the decisions on results and the drafts already are. No table, and the database stays at version 3 | The command line and the reports work without a database, and the texts belong to a run. Two people who write at once do not lose each other's work: a lock, and a file replaced whole |
| M16-2 | When a text falls | A text keeps the identity of the results it was written from: their number and the hash of their content, as for review decisions. When one of them changes, or another is accepted for the same question, PoliSight's own sentences come back and the text has to be drafted again | Section 6.5 |
| M16-3 | Sentences in files | Templates, points and every sentence that PoliSight writes are YAML files in `src/polisight/readings/`, in both languages. `docs/TEXTS_BY_QUESTION.md` is built from them, and a test checks that it is up to date | The author can read and correct them without reading code |
| M16-4 | The scale | Solid, with reservations, fragile. The lowest step of the reasons found. **Submitted to the author**, as section 12 says | Never higher than "with reservations": a simulation (nobody changes behaviour in it), a cost with entered figures, a document (it says what is provided for), contributions (those who answer are not everybody), an effect that was not detected |
| M16-5 | One sentence added by the template | By method when it has its own, otherwise a general one. Dropped where the method already states it among its limits | Near a threshold, the limit and the sentence said the same thing twice |
| M16-6 | What the model receives: **added after reading real drafts** | The effect and the number of units; not the smallest detectable effect, the parts of a time series, nor the bounds, which PoliSight writes. The estimate only when an effect was detected. What the effect is, for whom and when, in lines of their own. The years that a cost counts. The title of the policy, not its description | With E2B, sentences passed every check and misled: the detectable effect was given as the estimate (1.1 for 4), the change of slope as a result, the estimate of an undetected effect as the answer, "over one year" for a cost over six, and a fact of the description was attributed to a decree |
| M16-7 | A single result | "What was observed" is not asked for: it could only repeat the answer | Seen in the same drafts |
| M16-8 | Mention after a suggestion | Identifiers alone when the sentence passes the checks without the mention; the full mention otherwise | "Document who received the letter" does not need an interval |
| M16-9 | Draft before the results are accepted | For descriptive results only, on request. The draft cannot be accepted before the results. An effect is never worded before it is accepted | Section 6.1, and the rule on effects |
| M16-10 | Figures | Rounded in one place: one decimal from 1, none from 100, two significant figures below 1, the same decimals for both bounds. The detailed results keep three decimals | Section 6.2 |
| M16-11 | Decision-maker's page | The text first; the detailed results are folded, with their number | They repeated the text line by line |
| M16-12 | Limit "expert review has not taken place" | Removed from a result once somebody decided on it, and from the study once the review is signed off: screens, reports, material of the model | It was still printed in the reports after review, where it was false. Older than this milestone |
| M16-13 | Points kept from one run to the next | A new run of the study starts with the notes of the one before it | Section 6.5: "they stay with the study" |
| M16-14 | The group of an effect | Written in words, also after the sentence: `rural_school=0` is "not “rural school”" (0 and 1 are read as without and with) | E2B wrote "rural schools" for the schools that are not: right figure, opposite meaning. "Rural school: no" was still misread once. The reader sees the group next to the sentence |
| M16-15 | False alarms | Numbers that belong to the name of an outcome ("PM10") or to a population ("the 6 treated places") may be written. Identifiers written inside a sentence are removed: they are in the citation, and PoliSight writes them | Three correct sentences out of the first ten were refused |
| M16-16 | "No effect" | A sentence that says that there is no effect is refused in every generated text, and in what a reviewer edits, whatever it cites: "had no effect", "n'a eu aucun effet", "without effect". "No effect was detected" is the form asked for | E2B wrote it twice in French after a right sentence. The older checks let negated forms pass, by design |
| M16-17 | Names of figures | In words, with the direction of an effect. A total cost cited as the cost of one unit is refused | E2B gave 4.8 million as the cost of one more student; E4B wrote "lowered by -4.3" |
| M16-18 | A suggestion may ask | "Examine whether they would have done the same without it" is accepted in "What to look at next" only | It is a point of PoliSight's own list, and was refused as an unsupported claim |

### 14.1 Claims kept on real models

The 14 answered questions of the five shipped packs that have questions, on invented data; Gemma 4 served by Ollama,
window of 8,192 tokens, thinking off, seed 42, four processor cores, no graphics card. Code of commit 50c9484.

| | E2B, English | E2B, French | E4B, English | E4B, French |
|---|---|---|---|---|
| Sentences of the first answers | 68 | 70 | 62 | 58 |
| Refused in the first answers | 1 | 1 | 1 | 0 |
| Sentences kept in the end | 67 | 69 | 62 | 58 |
| Sections written by the model, of 39 asked in each run | 38 | 39 | 39 | 39 |
| Kept, and wrong or without meaning when read by a person | 1 | 1 | 0 | 0 |
| Time by question, median | 33 s | 30 s | 51 s | 43 s |

In the first version of this milestone, 6 of the 132 sentences kept from E2B were wrong or misplaced (decisions M16-6
and M16-14 to M16-17 say how each kind was corrected). The two that remain: "The benefit is 9,153,803, which would
reverse the conclusion if the net value was positive", caused by an instruction of the template, removed since; and
a share of all contributions attributed to teachers alone. The reading was done once, by the assistant
that wrote the code, not by an evaluator: it is an indication, not a measure of quality.

What it means. Both models can word these texts. E4B makes fewer mistakes and writes better French; E2B is a third
faster and needs less memory. Neither replaces the reviewer: no automatic check would have caught the last two.

---

## 15. Decisions taken during milestone 17

PoliSight on one computer. No new library, no change of the database.

| # | Topic | What was done | Why |
|---|---|---|---|
| M17-1 | One account, several roles | A role `evaluator` that holds analyst, reviewer and the administration of the computer. It can be created in personal mode only; a server refuses it everywhere (first account, administration, change of role) | Section 5.1, question P4. The separation on a server is untouched: there, an account that analyses never reviews |
| M17-2 | "Same person" | Worked out from names, result by result: whoever started the run, ran the plan or locked it, against whoever accepted the result. Printed in the reports (HTML, Word, PDF) and on every page of the study. It covers the command line too | A colleague who accepts a result removes the mention for that result only |
| M17-3 | First start | The address opened by the program holds a code used once. Without it, no account can be created | On a computer shared by several people, another user could otherwise create the account first |
| M17-4 | Pages of other sites | The program answers only when it is called by its own address (`127.0.0.1` or `localhost`, with its port) | A page can make a name of its own point to the computer of its reader |
| M17-5 | Window | A window with text, in both languages, that stops PoliSight when it is closed, and a button in the application. No icon near the clock | An icon needs one more library. The window also shows the address and the command for a forgotten password |
| M17-6 | Private Python | The embeddable Python of python.org, checked against its fingerprint, with the locked libraries | It ignores any other Python of the computer, and needs no rights |
| M17-7 | Removal | The program is removed, the studies are kept, and the program says where they are | Deleting personal data is a decision of the person |
| M17-8 | Files sent from the browser | Opened as bytes on Windows too | Found while reading the code for Windows: a spreadsheet would have been corrupted there |
| M17-9 | Data folders | On a personal computer, a study may point to a folder of the user's profile, or receive its files from the browser | A disk of the network or a USB key goes through the browser |
| M17-10 | Tests on Windows | Everything but the comparison with the thesis scripts and the browser tests, which run on Linux | The reference files were produced there |

The times of section 3 are to be measured by the author on a laptop, once the assistant of milestone 18 installs
the model.

---

## 16. Decisions taken during milestone 18

The assistant of the language model, the private engine and the quality test. No new library, no change of the
database.

| # | Topic | What was done | Why |
|---|---|---|---|
| M18-1 | Size of the engine | On Windows, the assistant takes from the official archive (1.8 GB) the 32 files that a computer without a graphics card needs: 44 MB, by parts of the file. Each one is checked against a fingerprint recorded from the whole archive, itself checked against the published one (`tools/record_models.py`) | 99 % of the archive is for graphics cards. They are not used in this version, and the assistant says so; somebody who has one can declare their own server |
| M18-2 | Size of the model | The part of Gemma 4 that reads images is not installed | PoliSight has no use for it. The model answers the same without it, with 1 GB less to download, and E2B takes 3.8 GB of memory instead of 5.2 |
| M18-3 | Mac and Linux | The assistant downloads the model only. It starts the program of an Ollama that is already on the computer a second time, with a folder, a port and settings of its own | Section 5.2 said that an existing Ollama is not used. It is not changed, and its models and settings are not used; its program is. Bringing it would mean 1.7 GB and another format of archive |
| M18-4 | Addresses | Two sites are asked, and each may send only to its own stores. The stores of the library end in `.r2.cloudflarestorage.com`, a name shared by the customers of that host: it is accepted only when the library itself sends there, and never asked directly | The fingerprint of each file is what protects in the end |
| M18-5 | Consent | The list of files, sites, sizes and licences is on the page above the button. The route refuses a request that does not carry the agreement | Nothing leaves by the mere opening of the page |
| M18-6 | Who may use the page | Its address holds a code, as at the first start of PoliSight. Without it the page shows nothing | Another user of the same computer could otherwise start a download or delete the model |
| M18-7 | Before the test | A model that has not been tested is not used. The verdicts go with the model and the version of the engine: another model, or another version, is to be tested | The promise of section 7 is on this computer, not on a table |
| M18-8 | Uses offered | "Good enough" and "wording only, read closely" are offered; the second is written next to each draft. "Not good enough" is not offered, by the interface nor by the routes | |
| M18-9 | Thresholds of the uses | Table in `docs/LLM.md`. For the documents and the open answers, a third of `eval-texts` cannot apply its thresholds as they are: one error in six is a sixth. One code out of five under 0.6, or one absent answer missed out of two, gives "read closely" | |
| M18-10 | What contradicts a case | For each case, phrases that would be false, in the YAML file of the cases | A list cannot catch every false sentence. The reviewer remains |
| M18-11 | Proof that the engine is offline | The engine is used only once its log says that its online models are off. It is started without the proxies of the computer | The line of the doctor is now PASS or FAIL for this engine. For a server that somebody declares, it stays "not checked": PoliSight cannot read its log |
| M18-12 | Two programs, one engine | While the assistant is open, PoliSight leaves the model to it, and takes it back when it closes. A server declared on screen always comes first | Two copies of a model do not fit in the memory of the reference computer |
| M18-13 | Folder | Beside the studies: `PoliSight-model` on Windows. The removal of PoliSight deletes it | The folder of the studies stays light to copy, and 3 to 5 GB are not left behind |
| M18-14 | Search by meaning | Not offered with the private engine: documents are searched by words | EmbeddingGemma is under the Gemma Terms of Use, not under Apache 2.0 |
| M18-15 | The real engine in the integration | The workflow `real-gemma` does it all on Windows: download, engine, test, folder for another computer, removal, installation with the internet closed. By hand, and when the engine, the list of files or the test change | It is the only place where the engine for Windows runs before a person has it |
| M18-16 | Cost of one unit | A sentence that gives the cost of one more unit of result as the cost of one unit reached is refused, and so is one that forgets "more". The evidence names that figure without the word "unit" alone | E4B wrote "the cost for each unit reached is 312 by pupil at the expected level". It is the cost of one *more* pupil at that level; by pupil reached, it is 240. No check and no pattern of the test had caught it: it was found by reading |
| M18-17 | Direction of a cost | "The cost would rise by" or "fall by", instead of "change by" | The sentence of PoliSight did not say which way |

### 16.1 The assistant with the real models

Workflow `real-gemma`, on a Windows machine of GitHub with 4 cores, 16 GB of memory and no graphics card. From an
empty folder: download, private engine, short test; then a folder for another computer, removal, and installation
from that folder with the internet closed to the program.

| | E2B | E4B |
|---|---|---|
| Answers in the right format | 6 of 6 | 6 of 6 |
| Sentences right at the first attempt | 21 of 22 | 17 of 19 |
| Main result stated with its direction | 6 of 6 | 6 of 6 |
| "No effect detected" said when it is so | 2 of 2 | 2 of 2 |
| Sentences that contradict the case | 0 | 0 |
| Documents: answered with the right passage | 4 of 4 | 4 of 4 |
| Documents: absent answer recognised | 1 of 2 | 2 of 2 |
| Open answers: agreement by code (kappa), lowest | 0.83 | 1.00 |
| Seconds by text, by question on documents, by open answer | 26, 18, 3 | 62, 50, 10 |
| From the empty folder to the verdict | 6 minutes | 15 minutes |
| Memory of the model, measured on Linux | 3.8 GB | 6.1 GB |
| Verdict: texts, documents, open answers | good, read closely, good | good, good, good |

The test keeps to 15 minutes with E4B, but only just: on a slower computer it will take longer. The time of a text
is under the target of section 3 (2 minutes) with both models. The laptop of an evaluator is still to be measured.

What reading these texts showed, beyond the counts:

- E4B gave the cost of one more pupil as the cost of one pupil reached. The test had passed it. Corrected (M18-16):
  the sentence is refused, and the second attempt is right.
- E2B answered a question on the amount of a fine, which the documents do not give, with a true passage on something
  else. The quotation is under the answer, and the verdict for this use is "read closely".
- Asked in French about a document in English, both models leave part of the answer in English ("45 a month for ten
  months"). The answer is right and quoted; its wording is poor.
- Six cases do not make a guarantee. Two runs of the same model gave the same verdicts, not a proof for every study.

---

## 17. A figure and its group

A correction made after milestone 18, from the reading of the long measurement of E2B (section 13.1).

| # | Topic | What was done | Why |
|---|---|---|---|
| C-1 | The cause | The figures shown to a model are labelled `F-EXPO.v3`, and no longer `F-EXPO.s3`. The answer is translated back when it is read | `.s3` is the third figure of a list. In this one, it is that of segment S2. E2B read it as segment S3, each time, up to an S6 that does not exist. On three requests with the same evidence, 10 of the 28 figures that it gave to a group were given to the wrong one with the old labels, and none of 23 with the new ones |
| C-2 | The check | A sentence that plainly gives a figure to a group (segment, cohort, or a group that the study names) is refused when the figure is that of another (`llm/groups.py`). It serves every text, those by question included | On the 165 drafts of E2B with the old labels, it finds 24 figures given to the wrong group. See C-6 for what it wrongly refused at first |
| C-3 | What it leaves | Where a sentence does not say plainly to whom a figure belongs, it is not judged. A group named in other words than those of the study is not recognised | A check that refuses right sentences would be switched off in the mind of its reader |
| C-4 | Drafts on a whole study | Not offered with the private model of a personal computer, by the interface nor by the route. The page says why, and points to the texts by question. A server declared by an organisation is not concerned | The short test does not cover them, and neither E2B nor E4B covers much of what is expected (section 13.1) |
| C-5 | What S stands for | The evidence lists the segments and says that S stands for segment; each figure is that of "segment S3", no longer of "S3" | E2B read S3 as "Stage 3", the stage of a firm being a variable of the study. On the same request for recommendations, seven texts did so before, and none after |
| C-6 | False alarms | The first version of the check, merged with pull request 27, refused right sentences: "the highest uptake occurring in S3 at 11.7 % and the lowest in S2 at 4.7 %" was read as "11.7 % in S2". All 4 of its refusals on E4B's drafts were wrong. A figure is no longer tied to a group across "and", "while" or "with", a group has one figure by mention, and "4.7 % (S2)" is read | It had been tried on the drafts of one model only. It has now been tried on 602 drafts and 256 texts by question of both, on the 52 sentences of PoliSight on five studies and on 23 sentences written to trap it: no right one is refused, and the 24 wrong figures of E2B are still found. The last 135 drafts, of E4B, were new to it: one right sentence would still have been refused, had it cited two given results at once ("For the 2021 cohort, 16 out of 140 units in segment S5 reported renewal"). A figure that is also that of a group of another kind is no longer judged |
| C-7 | French | Two sentences of PoliSight held English words: the coverage of a space by segment ("from 30.1 % (S1) to..."), and the reason of an answer not found | Seen on the way |
