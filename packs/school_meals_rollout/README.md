# Study pack: school meals rolled out by district (fictional)

A phased roll-out: districts enter the programme at three dates, and some are not covered
yet. Schools are observed every year. Nothing in it describes a real programme, and there
are no real data behind it.

| Dataset | Shape | File | Content |
|---|---|---|---|
| `schools_by_year` | unit panel, clustered by district | `school_year_records.csv` | one row per school and school year: attendance, pupils, rural or not, first year with meals |
| `parent_consultation` | qualitative corpus | `consultation_answers.csv` | open answers of parents and teachers; located at preparation, read from the milestone that builds the qualitative analysis |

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
