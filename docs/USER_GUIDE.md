# User guide

[Français](USER_GUIDE.fr.md)

PoliSight turns the administrative records of a support programme into a
documented picture of its beneficiaries. This guide follows one study from the
source files to the report, role by role. The method is described in
`docs/METHOD.md`.

## What PoliSight tells you, and what it does not

It describes structure: which groups of beneficiaries resemble each other,
which cases are unusual, how entry cohorts differ, what themes the project
descriptions carry.

- Structure is not an effect. Only a finding that names an evaluation design states an
  effect of the policy, with its interval and its assumptions; no other sentence of a
  report should be read as one.
- A segment is a statistical group, not an administrative category. It gives
  no right and no status to its members.
- An atypical case is a case to look at. It is not a suspicion and not a
  judgement on the unit.
- Every figure rests on five units or more. A smaller cell is shown as
  withheld, and a second one is withheld with it when the first could be found
  by subtraction.

## Signing in

Your administrator gives you a name, a password and a role. The interface is
available in English and French (switch at the top right) and in light or
dark. A session lasts eight hours.

## Analyst

1. **Create a study.** Studies, New study. Two ways:
   - *Describe a policy and add files*: step by step, without writing a file. See
     "Creating a study in the browser" below.
   - *From a study pack*: choose the pack that describes your sources and the
     directory, on the server, that holds the files. Ask your administrator where
     to put them.
2. **Start a run.** The run prepares the data (cleaning, linkage,
   pseudonymisation), analyses them and writes the reports. It takes from a
   few seconds to a few minutes. A run is never modified afterwards; a new set
   of files or a new version of the pack is a new run.
3. **Follow the next step.** The menu on the left holds every page of the study, in the order of the work:
   *Prepare*, *Results*, *Conclude*. Above it, *Next step* says what to do now, on every page: lock the plan, review
   the findings, sign off, read the reports. If somebody else must do it, their role is named. The page of studies says
   the same for each run.
4. **Read the run.**
   - *Overview*: where the study stands, what it asks and how far each answer is, units, retained number of
     segments, limits.
   - *Structure*: sizes, the profile of each segment on the original variables,
     the table used to choose the number of segments.
   - *Atypical cases*: counts by segment and the variables that set them apart.
     Units are never listed.
   - *Dynamics*: composition by entry cohort, and the survival signal for the
     cohorts whose observation window is complete.
   - *Text*: themes of the project descriptions, with their share by cohort.
   - *Data quality*: the journal of every transformation and what was lost at
     each step.
   - *Findings and review*: each finding with its statistical, robustness and
     interpretability filters, and its limits.
5. **Compare two runs** of a study (Compare runs): retained structure, cohorts, and
   how far the two segmentations agree on the units they share.
6. **Request drafted texts**, if your organisation runs a local model. Wait for
   the reviewer's sign-off first: the model then receives validated findings
   only. On a computer without a graphics card this takes minutes: the page shows how many
   requests are done and the time left. *Stop* ends the work after the request in progress and
   keeps what is written.

No screen shows the row of a unit. Two pages for analysts do show names or texts, and each
opening is recorded: *Unmatched names* and *Contributions*.

## Creating a study in the browser (analyst)

Five steps. Each is saved when you go to the next, and you can come back later: the study is
listed under *Studies being prepared*.

1. **Policy.** Its name, its dates, and how it was decided who receives it. That last field
   decides which evaluation designs are possible. If your organisation runs a local model, you
   can paste a decree or a circular: values are proposed with the words that support them, and
   nothing is filled in before you accept it.
2. **Files.** Send the data (CSV, Excel, Stata, SPSS, Parquet) and the texts of the policy (PDF, Word, HTML, text),
   then say what a row of each file is: a unit of the register, a complement on these units, a
   unit or a place in a period, a survey answer, a written contribution. When the headers are not
   on the first line, say how many lines stand above them.
3. **Columns.** *Read the columns* gives their types and counts, without any value.
   - Tick every column that names or numbers a person or an organisation. Some are ticked for
     you; check them all. Those columns are replaced by a code.
   - Say when each column was recorded: before the policy, by it, or after it. A result taken for
     a characteristic would distort everything that follows, so this is never assumed.
   - *Show frequent values* then helps with the others: only values shared by five rows or
     more, and quartiles.
   - The local model can propose roles. You accept them one by one.
   - A complement is attached to the register by a common key, or by names written in
     different ways.
4. **Questions.** Indicators, evaluation questions, theory of change. If you have them: the
   rule that says who is entitled, needed to simulate another one, and the costs, needed for
   cost analyses. Give each figure with its source.
5. **Check and create.** The data are prepared once, in a place that is erased, and you see
   counts of what was done. Then create the study and start a run.

A created study is not edited. To change what was declared, open it again under *Already
created*, correct it and create it again: this gives another study, and the runs of the first
keep their meaning.

## Planning an evaluation before the data (analyst)

The choices that decide whether an effect can be measured are made before a policy starts. When you
create a study, choose *I am planning the evaluation, before the data*. Five steps, saved as you go:

1. **Policy**, as above, without saying how it would be assigned.
2. **Expected data.** Describe the files as you expect them, even roughly: how many units inside and
   outside the policy, how many periods, what each file will record, who has it. *Copy into another
   version* lets you compare up to four ways of doing it: a draw by lot, waves, a threshold,
   everybody at once. What you leave out counts as absent.
3. **Questions**, as above. An indicator is attached to something that an expected file will record.
4. **Designs and size.** For each question, the designs that these data would allow, by the same
   table of rules as with data. A design that is not feasible says what would change that, and
   whether it can still be obtained. Then enter what the size rests on: a share or a spread, the
   effect that would matter to the decision, how many will take part. **Each figure needs its source,
   and PoliSight proposes none.** It answers with the smallest effect that this study could detect,
   and the size needed for the one that matters. Give a range when you are not sure: both ends are
   shown.
5. **Protocol.** Choose the version retained. PoliSight lists the data to ask for, with the question
   that fails without each one, and what is still to be settled. The document (Word, HTML, PDF) also
   says what the study will not be able to conclude.

Two questions of step 4 are easy to skip and matter most when units are followed over time: how
alike a unit is one period later, and many periods later. An outcome that drifts, such as an income,
makes a long study see less than the usual formula says. An earlier file on similar units gives both
figures.

*Seal the protocol* records its content with its hash, its author and its time. It is then never
edited: an amendment is sealed after it, with its reason. The time is that of your computer: to prove
a date to others, put the document in a public register of studies.

**When the data arrive**, choose *Add the files* in the last step, and give each file the name in the
study that it has in the plan. The study then goes through the usual steps. Its analysis plan starts
from the analyses of the protocol and still has to be locked: no effect is estimated on a protocol
alone. The page *Analysis plan* and the report say what changed since the protocol.

Every figure of a plan is a projection. None appears among the results.

## Names without a match (analyst)

**Unmatched names.** When files are attached by name, the names that found no unit are listed
with the nearest ones. Choose the unit you recognise, or say that there is none. Your decisions
apply to the next run of the study, where they can still be corrected.

## Files of Stata, SPSS and Parquet (analyst)

PoliSight reads them as they are, and says what it did, column by column, when you choose *Read the columns*.

- **Labels.** The words of the file for a column are proposed as its description. Codes are replaced by their labels.
  In a column of numbers where only a few codes have one, the numbers stay, and the page asks: "are they missing
  values?". 98 for "refused" would otherwise count as an age.
- **Missing values** that the file declares become missing. The page and the journal say how many.
- **Parquet.** A column that this version cannot read is named, and never given with wrong values. It happens with a
  column of yes and no that has empty cells. Save the file as CSV to use it.

A damaged file is refused, and nothing else stops.

## Taking tables and charts away

- **A chart**: PNG or SVG, under the chart. The picture holds its title, its source and its state: accepted by a
  reviewer, not reviewed, or not credible. That of an effect also holds its design and its interval. They stay in the
  image when you paste it in a document.
- **A table**: Excel or CSV, under the table.
- **Everything**: on the overview, *All the tables and results in one Excel file*. Its first sheet says whether they
  were reviewed. The name of each file says so too.

You take what you see on screen, no more. Each download is in the audit log.

## Saying how the policy works (analyst, reviewer)

The page *Policy and theory of change* draws the steps by which the policy is expected to work. An effect
measured at the end does not say through which step it came. Evidence is placed on each link for that.

- **The analyst** opens *Place a result here* on a link, chooses a result that a reviewer accepted (an effect, what a
  document says, a theme of the contributions), says whether it is for the link, against it or does not settle it, and
  why, in one sentence. A factor outside the policy receives evidence in the same way.
- **The reviewer** accepts or rejects it. Only then does the state of the link change.

A link has one of five states, and no score:

- *Documented by accepted evidence*
- *Accepted evidence goes against it*
- *Accepted evidence points both ways*
- *Examined, and not settled*
- *Nobody has examined it*

The links that nobody has examined come first in the table: they show where to look next.

PoliSight refuses four things.

- "No effect detected" cannot stand against a link: it does not mean that there is none.
- An effect is that of the whole policy. It can speak for or against a link only when that link goes straight from what
  the policy does to the outcome that was measured. Elsewhere, it can be placed without settling the link.
- The same result cannot stand on every link of a path: what is seen at its end says nothing of its middle.
- A sentence that states an effect needs a result that measures one.

If a result changes or is no longer accepted, the evidence that rests on it falls. A question of the type
*how it works, step by step* gets its text from the links: it is never surer than "with reservations", because no
design has estimated a link.

## Reviewer

The fourth filter of the method is yours: no finding is validated without you.

1. Open the run, page *Findings and review*. For each finding, read the statement, the three
   filters, the limits and the questions put to you.
2. Decide: **accept**, **accept with amendment** (give the segment a name, or add a comment
   that qualifies the finding), **reject**, or mark as an **artefact** of the
   data. A finding whose statistical filters failed cannot be validated; you
   can only confirm its rejection.
3. **Sign off** when no finding remains a candidate. A later decision removes
   the sign-off, and you sign again.
4. If texts were drafted by the local model, read each draft next to its
   evidence and accept or reject it. Automatic checks have already compared
   every figure with the findings and refused causal wording, but a draft
   stays a draft until you accept it. The texts of the evaluation questions are decided on
   in the page *Questions*: see "The text of a question" below.

An effect (a finding that names an evaluation design) is reviewed with more care. Read its
interval, its diagnostics and its assumptions, then answer the seven questions of the
checklist; the answers are kept and printed in the report. An amendment narrows the
reading and never changes a figure. A result marked **not credible** failed a decisive
diagnostic: it is shown, and nobody can accept it.

After the sign-off, the reports are written again from your decisions (tab
*Reports*, "After the expert review"): they show the names you gave, leave out
what you rejected and carry the texts you accepted, marked as such.

## Decision-maker

You see the runs that a reviewer signed off, and in them the validated
findings, the accepted texts and the reports after review. Nothing you see is
provisional, and nothing is at unit level.

An effect is always shown with its design, its interval and its assumptions. "No effect was
detected" does not mean that there is none: the sentence gives the size that the study
would likely have seen.

Read each finding with its limits. They say what the data cannot show: an
observation window that is still open, a variable that is documented for part
of the beneficiaries only, a group too small to describe.

## Preparing an impact evaluation (analyst, reviewer)

The page *Design advisor* lists every evaluation design PoliSight knows and
says, for this study, whether it is feasible, feasible on conditions or not
feasible, with the reason and the data that would change the answer. The
verdicts come from a table of rules, not from a model; their thresholds are
conventions. No effect is estimated there.

*Smallest detectable effect* is an approximation. For difference in
differences and staggered entry, it takes account of an outcome that changes
slowly from one period to the next, as income or employment do, from the
periods before the start. With a single period before, it is an upper bound.

The page *Analysis plan* starts with the analyses that the study proposes, if any. Add, change or
remove some: the question, the design (with the advisor's verdict next to it), the outcomes, the
groups to look at separately, the parameters. *Check the plan* says what is missing. **Lock the
plan and run it** records the plan with its hash and time before the outcomes are analysed, then
estimates the effects. A locked plan cannot be edited, and a run holds one plan. To change your
mind, start another run, choose *Amends the plan of another run* and give the reason: both plans
are kept.

When a design compares periods or units around a threshold, the effect comes with a
chart:

- *Estimate by period since entry*: before entry the estimates should stay near zero. A
  passed test of earlier trends does not prove that trends would have stayed parallel.
- *Outcome around the cut-off*: the jump at the line is the effect, for units
  near the cut-off only.
- *Treated places and their weighted comparison*: before the vertical line the two
  curves should stay close; the gap after it is the effect. The list below the chart
  names the comparison places and their weights.
- *Series and its projection from the earlier trend*: the gap after the line is the
  effect only if nothing else changed at that date. Read the limits: they list every
  event declared in the period.

An interval that runs to infinity means that too few places exist to rule anything out,
not that the effect is large.

A line "For comparison only" gives other estimates of the same quantity. They are not
findings. When two designs answer one question, read them together: if they differ, at
least one assumption fails.

For a study with a register of beneficiaries, the same page ends with what is ready for
an evaluation: six conditions (segments to stratify on, a calendar of cohorts, a
comparison pool, an outcome after entry, the same outcome before entry, participants
with comparable units in the pool), each met or not, and a calendar that shows for how
many units of each cohort the outcome is already observed. It holds no estimate. Take
it to the people who would design the evaluation.

## Rule changes and value for money (analyst, reviewer)

To write another rule, add an analysis with the design "What-if simulation of a rule change" in
the page *Analysis plan*: each condition is a variable, a comparison and a value.

When the study pack declares other rules, a finding says how many units would enter and
leave, who they are by group, and what it would cost. The simulation is static: nobody
changes what they do. When few units would move, their number and the costs that would
reveal it are withheld.

A cost analysis uses an effect that a reviewer has accepted. Until then the page *Analysis
plan* says that it is waiting. Once the effect is accepted, the analyst opens that page
and presses **Run what was waiting**. If the reviewer later takes the acceptance back,
the cost result is shown as not credible.

Read a cost result in this order:

- the figures entered by hand, each with its source: rate, prices, values, thresholds;
- the assumptions: the effect is applied to every unit reached, although it was estimated
  on some of them;
- the range, and the share of the draws in which the conclusion is the same;
- what is not valued. It is not zero.

"No cost per unit is given" means that the effect was not detected, not that the policy
costs nothing. A result that starts with "Scenario" rests on an effect entered by hand: it
supports no recommendation.

## Documents and open answers (analyst, reviewer)

Both can also be done on the server, with `polisight library` and `polisight qual`.

**Tab *Documents*.** The documents that the study declares are read when the data are
prepared; others can be added there. They are policy texts:
a file that holds personal data does not belong there. An answer gives statements, each
with the exact words of the document and their place. The analyst keeps the answers worth
reviewing: they become findings.

The reviewer compares the statement with the words below it. The application has checked
that these words stand in the document and that no figure was added. It cannot check that
they support the statement. "Not found in the documents" means that the search and the
model found nothing, not that nothing is written: look at the nearest passages, and ask
again with the words of the documents.

**Tab *Contributions***, for open answers, in this order:

1. *Codebook*. The model can draft one from a sample. Rewrite it: one subject by code, a
   definition in your own words. You approve it in your own name. A definition that repeats a
   contribution is refused, because definitions are printed.
2. *Coding by the local model*. It gives each contribution the codes of the list, or none.
3. *Coding of a sample by a person*. 100 contributions, drawn at random, are shown one after the
   other. At least 50 are needed. Until the sample is finished, the application shows nothing of
   what the model gave.
4. *Agreement between the two*. Kappa is 1 when both codings always agree and 0 when they agree no more than
   chance would. Under 0.60 the theme is not credible. Then write the themes as findings.

If agreement is low, the definition is usually unclear. Correct the codebook, approve it,
code again and draw a new sample: the former one served to correct the codebook, so it no
longer says how good it is.

Reading a theme: 22 % is a share of the contributions, not of the population. Those who
answer a consultation are not a sample of those concerned. A theme whose agreement is not
assessed stays a candidate: a reviewer cannot accept it, and can sign off without it.

Once the sample is coded, the analyst can read the contributions under a code. The reading is
recorded. Reviewers and decision-makers do not see them, and none may be quoted.

## The study by question, and the follow-up of recommendations (all study roles)

The page *Questions* gives, for each evaluation question, its state and the results that
answer it. A decision-maker sees accepted results only, and still sees when others await a
reviewer. *How the question was handled* gives the design, the verdict of the advisor and, when
no answer is possible, the data that would allow one. The page *Policy* shows what the
evaluators declared, with the theory of change: hypotheses, not results.

### The text of a question

Under each question that has an accepted answer, the application gives a short text in five sections:

| Section | Written by |
|---|---|
| Answer in brief | PoliSight, or the local model once a reviewer accepted its text |
| What was observed | the same |
| How sure we are | PoliSight, always |
| What cannot be concluded | PoliSight, always |
| What to look at next | PoliSight, or the local model once a reviewer accepted its text |

These texts exist without any model. In small print after each sentence, PoliSight writes the method, the
interval and the identifier of the result. It does so for the sentences of the model too: a sentence never
travels without them.

**How sure we are** has three steps. They speak of the evidence, never of the policy:

- **Solid**: an effect was detected by a method that the way of assigning the policy allows, every check
  passed, and the analysis was planned; or the groups found in a population are stable and distinct.
- **With reservations**: the method rests on assumptions that the data cannot prove, a check gave a warning,
  or no effect was detected. A simulation, a cost, a document or a consultation is never higher than this.
- **Fragile**: the analysis was not planned, several methods disagree, or the effect is an assumption.

The reasons are listed under the step. `docs/TEXTS_BY_QUESTION.md` gives the whole scale.

**With a local model**, an analyst or a reviewer presses *Draft the texts with the local model*. The model
receives the accepted results of one question at a time. Then a reviewer decides on each section:

- **Accept**: the text replaces PoliSight's, in the application and in the reports.
- **Edit**: change the sentences, then save. They go through the same checks as those of the model.
- **Reject**, or *Withdraw this text* later: PoliSight's own sentences come back.

On your own computer, a note next to each draft says when the test of the model asked for a close reading. Whatever
the model, compare each sentence with the result below it: the checks refuse wrong figures and effects that were
not established, not every sentence that says a little less or a little more.

When a result that a text rests on changes, the text is no longer shown and has to be drafted again. Texts are
drafted in the language of the screen; the other language keeps PoliSight's sentences until a text is accepted
in it.

**Points to consider** are questions that this kind of policy calls for: take-up, behaviour around a threshold,
upkeep of what was built. Tick those you looked at and add a comment. They stay with the study from one run to
the next, and enter the report only when you tick *Put it in the report*. Under "What to look at next", a
reviewer can turn a point into a recommendation: its results are attached.

### Recommendations

**Recommendations** are followed up on a page of their own, in the top menu:

- an analyst or a reviewer presses **Follow up** on a recommendation of the local model that a
  reviewer accepted, in *Insights and recommendations*;
- or a reviewer writes one there. It has to rest on accepted results. A sentence that claims an
  effect that no accepted result supports is refused, and so is one that labels people.

Every study role can record a change: status (proposed, accepted, in progress, done, dropped),
owner, due date, note. Dropping a recommendation asks for a reason. Nothing is erased: each
change stays with its author and its time. Nobody is notified, so consult the list, or export it.

When a result is no longer accepted, the recommendations that rested on it say so.

## Reports

When the study declares evaluation questions, the report follows them, and its first chapter
gives the answers in brief, from accepted results only. Under each question comes its text, with who wrote it,
then the results in detail.

Each run produces a report in English and French, as a self-contained web
page, a Word document and, where the server has the PDF library, a PDF. The
methods annex states the parameters, the library versions and the hash of the
inputs, so that a run can be reproduced. Every download is logged.

## Getting help

Questions about access and data locations go to your administrator. To report
a problem in the software, see `CONTRIBUTING.md`; never attach real data.
