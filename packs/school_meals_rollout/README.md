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
districts enter at several dates. The estimators arrive in a later milestone.
