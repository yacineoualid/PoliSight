# Study pack: school meals rolled out by district (fictional)

A phased roll-out: districts enter the programme at three dates, and some are not covered
yet. Schools are observed every year. Nothing in it describes a real programme, and there
are no real data behind it.

| Dataset | Shape | File | Content |
|---|---|---|---|
| `schools_by_year` | unit panel, clustered by district | `school_year_records.csv` | one row per school and school year: attendance, pupils, rural or not, first year with meals |
| `parent_consultation` | qualitative corpus | `consultation_answers.csv`, `names_to_remove.txt` | 240 open answers of parents and teachers, in English and French; contact details and the listed names are removed at preparation |

School codes are replaced by pseudonyms at preparation; the correspondence is written to
the encrypted vault.

```bash
polisight synth --pack school_meals_rollout --out /tmp/polisight-meals/data --units 300
```

```bash
polisight prepare --pack packs/school_meals_rollout --data /tmp/polisight-meals/data --out /tmp/polisight-meals/run --vault /tmp/polisight-meals/vault
```

```bash
polisight advise --pack packs/school_meals_rollout --run /tmp/polisight-meals/run
```

`--units` is the number of schools. The advisor finds the staggered-entry design
feasible on conditions, and plain difference in differences not feasible because
districts enter at several dates. Lock the plan the pack proposes, run it and write the
report:

```bash
polisight plan draft --pack packs/school_meals_rollout --out /tmp/polisight-meals/plan.yaml
```

```bash
polisight plan lock --pack packs/school_meals_rollout --plan /tmp/polisight-meals/plan.yaml --out /tmp/polisight-meals/plan.lock.json --by analyst
```

```bash
polisight run --pack packs/school_meals_rollout --run /tmp/polisight-meals/run --plan-lock /tmp/polisight-meals/plan.lock.json --method impact.staggered
```

```bash
polisight report --pack packs/school_meals_rollout --run /tmp/polisight-meals/run
```

The planted effect grows with the years since entry. The report shows the estimate year
by year, and next to it the usual two-way regression, which is too low here because it
compares late districts with districts already in the programme.

A cost analysis uses only an effect that a reviewer has accepted, with the seven
questions of the checklist answered:

```bash
polisight review --run /tmp/polisight-meals/run --finding F-0001 --decision accepted --reviewer reviewer --answer estimand=yes assignment=yes assumptions=yes diagnostics=yes precision=yes deviations=yes wording=yes
```

```bash
polisight cost --pack packs/school_meals_rollout --run /tmp/polisight-meals/run
```

```bash
polisight report --pack packs/school_meals_rollout --run /tmp/polisight-meals/run
```

The first result gives the cost of one point of attendance for the public budget. The
second sets the value of attendance against all costs, teachers' time included, and
lists what is not valued. All prices, rates and values are invented.

## Coding the consultation

`codebook.yaml` is an example of a codebook that a person wrote. Keep yours outside the
pack: a change to a file of the pack makes it another version of the study. The stub that
ships with PoliSight stands for a model server here; it only matches words, and codes
worse than a model. In another terminal:

```bash
polisight llm stub --port 11435
```

```bash
polisight qual approve --run /tmp/polisight-meals/run --codebook packs/school_meals_rollout/codebook.yaml --by analyst
```

```bash
polisight qual code --run /tmp/polisight-meals/run --base-url http://127.0.0.1:11435/v1 --model stub
```

```bash
polisight qual sample --run /tmp/polisight-meals/run
```

A person now opens `qualitative/sample.csv` in the run directory, writes 1 under each code
that applies, and 1 under `done` for each contribution read, for 50 contributions at least.
Then:

```bash
polisight qual agreement --run /tmp/polisight-meals/run --pack packs/school_meals_rollout --by person
```

```bash
polisight run --pack packs/school_meals_rollout --run /tmp/polisight-meals/run --method qualitative.themes
```

```bash
polisight report --pack packs/school_meals_rollout --run /tmp/polisight-meals/run
```

Without the filled sheet the last three commands work as well: every theme stays a candidate,
"agreement not assessed".
