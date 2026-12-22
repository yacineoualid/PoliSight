# Study pack: study grant under an income threshold (fictional)

A rule with an eligibility threshold: households at or below a yearly income are entitled
to a grant. Applicants on both sides of the threshold are recorded, and not every
entitled applicant claims the grant. Nothing in it describes a real scheme, and there
are no real data behind it.

| Source | File | Content |
|---|---|---|
| `applications` | `grant_applications.csv` | one row per applicant: household income (the score of the rule), profile at application, whether the grant was paid, enrolment in a second year and credits earned |

```bash
polisight synth --pack study_grant_threshold --out /tmp/polisight-grant/data --units 2000
```

```bash
polisight prepare --pack packs/study_grant_threshold --data /tmp/polisight-grant/data --out /tmp/polisight-grant/run --vault /tmp/polisight-grant/vault
```

```bash
polisight advise --pack packs/study_grant_threshold --run /tmp/polisight-grant/run
```

The advisor finds a regression discontinuity feasible on conditions and prefers it to
matching. Lock the plan the pack proposes, run it and write the report:

```bash
polisight plan draft --pack packs/study_grant_threshold --out /tmp/polisight-grant/plan.yaml
```

```bash
polisight plan lock --pack packs/study_grant_threshold --plan /tmp/polisight-grant/plan.yaml --out /tmp/polisight-grant/plan.lock.json --by analyst
```

```bash
polisight run --pack packs/study_grant_threshold --run /tmp/polisight-grant/run --plan-lock /tmp/polisight-grant/plan.lock.json --method impact.rd
```

```bash
polisight report --pack packs/study_grant_threshold --run /tmp/polisight-grant/run
```

Not every entitled applicant claims the grant, so the effect is the one on applicants
near the threshold who take the grant because they are entitled. The generator plants 12
points on enrolment and 4 credits. With 2,000 applicants the intervals are wide: only
those near the threshold count, and the report gives the smallest effect that the study
could have detected.
