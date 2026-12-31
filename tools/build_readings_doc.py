"""Write `docs/TEXTS_BY_QUESTION.md` from the templates, the points and the sentences of the engine.

The document is what the author reviews: which sections a model may word, the scale of certainty, and the
points by kind of policy, in both languages. `tests/test_readings.py` checks that it is up to date.

    python tools/build_readings_doc.py
"""

from __future__ import annotations

from pathlib import Path

from polisight.readings.rules import KAPPA_ENOUGH, SCALE, T
from polisight.readings.template import SECTIONS, TITLES, WORDED, points_by_kind, templates

TARGET = Path(__file__).resolve().parents[1] / "docs" / "TEXTS_BY_QUESTION.md"
KINDS = {"any": "Any kind of policy", "tax_or_transfer": "Tax or transfer", "regulation": "Regulation",
         "programme": "Programme", "investment": "Investment", "information": "Information",
         "service": "Service"}
WHEN = {
    "solid": "an effect was detected by a design that the way of assigning the policy allows, every check "
             "passed, and the analysis was planned; or the groups of a population are stable and do not "
             "overlap",
    "reserved": "the method rests on assumptions that the data cannot prove; or a check gave a warning; or "
                "no effect was detected; or groups overlap; or the answer is a simulation, a cost with "
                "figures entered by hand, a document, or contributions coded with an agreement of at least "
                f"{KAPPA_ENOUGH:.2f}",
    "fragile": "the analysis was not planned; or several methods disagree; or no stable group was found; or "
               "the data hold only today's beneficiaries; or the effect is an entered assumption; or the "
               f"agreement on the contributions is under {KAPPA_ENOUGH:.2f}"}
HEAD = """# Texts by evaluation question

Written by `python tools/build_readings_doc.py` from `src/polisight/readings/`. Change the YAML files there,
not this page.

**Submitted to the author.** The scale of certainty and the points by kind of policy are evaluation practice
more than software. They are not final before the author has read them.

## The sections

| Section | In French | Written by |
|---|---|---|
"""
SCALE_HEAD = """
"Where this question stands" replaces the others when a question has no accepted answer. The method, the
interval and the identifier of a result are written after each sentence by PoliSight, whoever wrote the
sentence.

## The scale: how sure we are

It speaks of the evidence behind an answer, never of the policy nor of a unit. When several reasons apply, the
lowest step is kept. A cost is never surer than the effect it rests on.

| Step | In French | When |
|---|---|---|
"""
CANNOT_HEAD = """
A question whose results all failed a decisive check, or were refused by the reviewer, has no step: "No
credible result".

## What cannot be concluded

PoliSight derives it from the results: checks that failed, effects that were not detected, analyses outside
the plan, and the limits of the methods. The template adds one sentence.

| Template | Method | Sentence | In French |
|---|---|---|---|
"""
POINTS_HEAD = """
## What to look at next: points by kind of policy

A model may choose one or two of them and word them for the policy; without a model, the first two are shown.
The evaluator has the whole list next to each question. In the last column, the text a point suits best comes
first.
"""
HOW_HEAD = """
## How it works: the words of the theory of change

A question on how the policy works is answered from the results that an analyst placed on the links of the
theory of change and that a reviewer accepted. **No model words it**: these sentences are a closed list. A
link has one of five states, and no count nor score. The scale stops at "With "
                                                                        "reservations", since no design has
estimated a link, and falls to "Fragile" as long as one of the links asked about is not documented.

| Where | Sentence | In French |
|---|---|---|
"""
HOW = {"how_supported": "a link that a result speaks for, and none against",
       "how_contradicted": "a link that a result speaks against, and none for", "how_mixed": "a link with "
                                                                                             "both",
       "how_unsettled": "a link where results were placed and none settles it",
       "how_unexamined": "a link on which nothing was accepted",
       "how_supports": "a result placed for a link", "how_against": "a result placed against it",
       "how_leaves": "a result that does not settle it", "how_factor_supports": "a factor outside the policy",
       "how_factor_against": "a factor outside the policy", "how_factor_leaves": "a factor outside the "
                                                                                 "policy",
       "how_no_design": "how sure we are", "how_open": "how sure we are", "how_weak": "how sure we are",
       "how_next": "what to look at next", "how_next_factor": "what to look at next"}
PACK = """
## What a study pack may change

```yaml
readings:
  templates:
    effect:                                   # reached, effect, rule, value, voices
      title: {en: Results of the scheme, fr: Résultats du dispositif}
      observed: one claim by outcome, the main one first       # what is asked of the model
      leave_out: [next]                       # brief, observed or next
  points:                                     # shown before those of the kind of policy
    - id: forms
      for: [reached, voices]
      title: {en: Forms, fr: Formulaires}
      text: {en: "Is the form understood?", fr: "Le formulaire est-il compris ?"}
```

A pack cannot remove "How sure we are" nor "What cannot be concluded", nor have a model write them.
"""


def _table(rows: list[tuple[str, ...]]) -> str:
    return "".join(f"| {' | '.join(row)} |\n" for row in rows)


def build() -> str:
    by = {True: "PoliSight, or a local model once a reviewer accepted its text", False: "PoliSight, always"}
    out = HEAD + _table([(TITLES[n]["en"], TITLES[n]["fr"], by[n in WORDED]) for n in SECTIONS])
    out += SCALE_HEAD + _table([(label["en"], label["fr"], WHEN[key]) for key, label in SCALE.values()])
    rows = []
    for template in templates():
        own = [(f"`{name}`", t) for name, listed in template.cannot.by_method.items() for t in listed]
        rows += [(template.title["en"], name, t["en"], t["fr"])
                 for name, t in [*own, *(("any other", t) for t in template.cannot.always)]]
    out += CANNOT_HEAD + _table(rows)
    out += HOW_HEAD + _table([(where, T[key]["en"], T[key]["fr"]) for key, where in HOW.items()])
    out += POINTS_HEAD
    titles = {t.id: t.title["en"] for t in templates()}
    for kind, listed in points_by_kind().items():
        out += f"\n### {KINDS[kind]}\n\n| Point | Question | In French | Used for |\n|---|---|---|---|\n"
        out += _table([(p.title["en"], p.text["en"], p.text["fr"], "; ".join(titles[t] for t in p.for_))
                       for p in listed])
    return out + PACK


if __name__ == "__main__":
    TARGET.write_text(build(), encoding="utf-8")
    print(f"written: {TARGET.name}")
