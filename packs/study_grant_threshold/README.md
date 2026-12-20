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

The advisor finds a fuzzy regression discontinuity feasible on conditions and prefers
it to matching. The estimator itself arrives in a later milestone.
