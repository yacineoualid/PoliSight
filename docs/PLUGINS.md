# Adding a method as a plug-in

A method that PoliSight does not ship can be added as a plug-in: a Python package, installed next
to PoliSight, that declares a method. Nothing in PoliSight changes. A complete example is in
`examples/plugin_method/`: a randomisation test for a trial.

## What PoliSight guarantees, and what it does not

A plug-in is code that the administrator chose to install; PoliSight does not sandbox it. It runs
with the rights of PoliSight. **Install only code that you trust, as for any program.**

What the engine guarantees is narrower, and is tested:

- a method reaches data only through its context, which serves the datasets and the roles that the
  method declared, and outcomes measured after the start of the policy only under a locked plan;
- the context gives it one directory to write in;
- its findings pass through the same gate as every other: minimum cell size, review, reports;
- the record of each run names the method, its version and the distribution that provides it.

These are rules for a method that uses its context. Nothing prevents hostile code from opening a
file or a connection by itself.

## A method in two parts

**The declaration** (`spec`, a `MethodSpec`) is data. The registry, the advisor, the plan and the
reports read it without running anything.

| Field | Meaning |
|---|---|
| `id`, `version` | `family.name`, unique among installed methods. Change the version when results can change |
| `family` | `impact`, `simulation`, `cost`, `document` or `qualitative` |
| `title` | in English, and in French for a French report |
| `answers` | types of evaluation question it answers (`core/evaluation.py`) |
| `requires` | shapes of data it works on, with the roles it needs and those it can use |
| `finding_kinds` | kinds of finding it gives, from the closed list of `findings/model.py` |
| `needs_locked_plan` | `True` for effects, simulations and costs: the registry refuses otherwise |
| `assignment` | ways of assigning a policy for which the design is valid |
| `estimand`, `assumptions`, `diagnostics` | required for an effect. An assumption is testable `no` or `partly`, never `yes` |
| `parameters` | a pydantic model of what a plan may set |

**The method** (`run(ctx, params)`) receives a `MethodContext`:

| | |
|---|---|
| `ctx.entry` | the entry of the plan: question, dataset, outcomes, level, parameters |
| `ctx.dataset(name, roles)` | the rows, restricted to the variables of these roles |
| `ctx.seed` | the seed of the run. Use it for every random draw: two runs must give the same files |
| `ctx.findings.stats()` | builder of statistics. It withholds figures under the minimum cell |
| `ctx.findings.add(...)` | adds a finding, with its sentence in English and in French |
| `ctx.directory` | the directory of the method |
| `ctx.journal` | the record of what was done: counts only, never a value of a row |

It returns `MethodResult(findings=ctx.findings.findings, limits=[...])`.

Modules meant for plug-ins: `polisight.methods.spec`, `polisight.methods.context`,
`polisight.findings.model`, `polisight.validation.filters`. The rest can change without notice.

## Rules for an effect

- A finding of kind `impact_estimate` carries an `ImpactBlock`: what is estimated, for whom, the
  design, an interval, the assumptions and at least one diagnostic.
- A failed diagnostic declared `not_credible` makes the result not credible. It is shown, and
  nobody can accept it. Decide the thresholds before you look at results.
- The sentence says "estimated effect", names the design and gives the interval. When the interval
  holds zero it says that no effect was detected.
- Never put a value of a row, a name or an identifier in a sentence, a statistic or the journal.

## Declaring the package

```toml
[project.entry-points."polisight.methods"]
permutation = "polisight_permutation:Permutation"
```

A plug-in that cannot be loaded, or whose declaration is incomplete, stops PoliSight with a message
that names it. It is never skipped in silence.

## What the advisor says

The decision table judges the designs that PoliSight ships. For a plug-in it checks what the plug-in
declares: the shape and roles of the data (row `P1` when they do not fit), and how the policy is
assigned (row `P2`). When both fit, the design is **feasible on conditions** (row `P3`), never feasible
outright, and the condition says that no row of the table judges it (`P4`). It is listed after the
designs of the table. A design refused by row `P2` does not run.

## Before you rely on it

PoliSight checks its own designs on simulated data where the effect is known. Do the same:

- the estimate recovers a planted effect;
- over a few hundred simulated datasets, an interval at 95 % holds the true effect about 95 times
  in 100, and a study without effect is "detected" about 5 times in 100;
- each diagnostic fails when you plant the problem it looks for.

`tests/test_plugins.py` does the first two for the example.

## Installing on a server without internet access

Build the wheel on a connected machine (`pip wheel --no-deps .`), check its licence and those of
what it needs, copy it, and install it in the image with `pip install --no-index --no-deps <file>`.
