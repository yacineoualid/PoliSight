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

1. **Create a study.** Studies, New study. Choose the study pack that describes
   your sources and the directory, on the server, that holds the files. Files
   are never uploaded through the browser: ask your administrator where to put
   them.
2. **Start a run.** The run prepares the data (cleaning, linkage,
   pseudonymisation), analyses them and writes the reports. It takes from a
   few seconds to a few minutes. A run is never modified afterwards; a new set
   of files or a new version of the pack is a new run.
3. **Read the run.**
   - *Overview*: units, retained number of segments, stability, findings.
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
4. **Compare two runs** of a study (Compare runs): retained structure, cohorts, and
   how far the two segmentations agree on the units they share.
5. **Request drafted texts**, if your organisation runs a local model. Wait for
   the reviewer's sign-off first: the model then receives validated findings
   only.

Work at unit level (for example the linkage review queue) is done on the
server with the command line, never in the browser.

## Reviewer

The fourth filter of the method is yours: no finding is validated without you.

1. Open the run, tab *Findings and review*. For each finding, read the statement, the three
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
   stays a draft until you accept it.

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

The tab *Design advisor* lists every evaluation design PoliSight knows and
says, for this study, whether it is feasible, feasible on conditions or not
feasible, with the reason and the data that would change the answer. The
verdicts come from a table of rules, not from a model; their thresholds are
conventions. No effect is estimated there. Below it, *Planned analyses* lists the analyses
that the study pack proposes. **Lock the plan and run it** records the plan with its hash
and time before the outcomes are analysed, then estimates the effects; a locked plan
cannot be edited, and a run holds one plan.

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

For a study with a register of beneficiaries, the same tab ends with what is ready for
an evaluation: six conditions (segments to stratify on, a calendar of cohorts, a
comparison pool, an outcome after entry, the same outcome before entry, participants
with comparable units in the pool), each met or not, and a calendar that shows for how
many units of each cohort the outcome is already observed. It holds no estimate. Take
it to the people who would design the evaluation.

## Rule changes and value for money (analyst, reviewer)

When the study pack declares other rules, a finding says how many units would enter and
leave, who they are by group, and what it would cost. The simulation is static: nobody
changes what they do. When few units would move, their number and the costs that would
reveal it are withheld.

A cost analysis uses an effect that a reviewer has accepted. Until then the tab *Design
advisor* says that it is waiting. Once the effect is accepted, the analyst opens that tab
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

In this version the analyst works on both from the command line; the findings are reviewed
in the application like all others.

**Questions to the documents** (`polisight library`). The documents that the study pack
declares are read when the data are prepared; others can be added. They are policy texts:
a file that holds personal data does not belong there. An answer gives statements, each
with the exact words of the document and their place. The analyst keeps the answers worth
reviewing.

The reviewer compares the statement with the words below it. The application has checked
that these words stand in the document and that no figure was added. It cannot check that
they support the statement. "Not found in the documents" means that the search and the
model found nothing, not that nothing is written: look at the nearest passages, and ask
again with the words of the documents.

**Open answers** (`polisight qual`), in this order:

1. `propose` (optional): the model drafts a codebook from a sample. Rewrite it: one subject
   by code, a definition in your own words.
2. `approve`: a person puts their name to the codebook. A definition that repeats a
   contribution is refused, because definitions are printed.
3. `code`: the model gives each contribution the codes of the list, or none.
4. `sample`: writes 100 contributions, drawn at random, in a sheet. Somebody who has not
   seen the model's codes fills it in. At least 50 are needed.
5. `agreement`: compares both codings. Kappa is 1 when they always agree and 0 when they
   agree no more than chance would. Under 0.60 the theme is not credible.
6. `run --method qualitative.themes`: writes the findings.

If agreement is low, the definition is usually unclear. Correct the codebook, approve it,
code again and draw a new sample: the former one served to correct the codebook, so it no
longer says how good it is.

Reading a theme: 22 % is a share of the contributions, not of the population. Those who
answer a consultation are not a sample of those concerned. A theme whose agreement is not
assessed stays a candidate: a reviewer cannot accept it, and can sign off without it.

The analyst can read the contributions under a code (`polisight qual read`). They are
written to a file on the server, and the reading is noted. Reviewers and decision-makers
do not see them, and none may be quoted.

## The study by question, and the follow-up of recommendations (all study roles)

The tab *Questions* gives, for each evaluation question, its state and the results that
answer it. A decision-maker sees accepted results only, and still sees when others await a
reviewer. *How the question was handled* gives the design, the verdict of the advisor and, when
no answer is possible, the data that would allow one. The tab *Policy* shows what the
evaluators declared, with the theory of change: hypotheses, not results.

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
gives the answers in brief, from accepted results only.

Each run produces a report in English and French, as a self-contained web
page, a Word document and, where the server has the PDF library, a PDF. The
methods annex states the parameters, the library versions and the hash of the
inputs, so that a run can be reproduced. Every download is logged.

## Getting help

Questions about access and data locations go to your administrator. To report
a problem in the software, see `CONTRIBUTING.md`; never attach real data.
