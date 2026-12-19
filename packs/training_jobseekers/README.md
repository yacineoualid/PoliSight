# Study pack: vocational training for jobseekers (fictional)

A second case, with individuals as units, written to show that the engine is not tied
to the first one. Nothing in it describes a real programme, and there are no real data
behind it.

| Source | File | Content |
|---|---|---|
| `enrolment` | `enrolment_register.csv` | one row per trainee: intake year, profile at entry, training field, allowance, free-text goal |
| `attendance` | `attendance_certification.csv` | attendance rate and certificate, linked by trainee number |
| `followup` | `placement_followup.csv` | employment six months after the course, for part of the trainees, linked by name |
| `employment` | `employment_records.csv` | months in work in the twelve months before the application and after the course, linked by trainee number |
| comparison pool | `waiting_list.csv` | applicants who did not enter, without names or numbers; read only by `polisight counterfactual`, never stored |

Write synthetic files and run it:

```bash
polisight synth --pack training_jobseekers --out /tmp/polisight-training/data
```

```bash
polisight prepare --pack packs/training_jobseekers --data /tmp/polisight-training/data --out /tmp/polisight-training/run --vault /tmp/polisight-training/vault
```

```bash
polisight analyse --pack packs/training_jobseekers --run /tmp/polisight-training/run
```

```bash
polisight report --pack packs/training_jobseekers --run /tmp/polisight-training/run
```

What the pack must not be read as: certification and employment rates by segment describe
who the trainees are and what happened to them. With no comparison group, they say nothing
about what the course changed.

Prepare an impact evaluation from the run (separate from the findings):

```bash
polisight counterfactual --pack packs/training_jobseekers --run /tmp/polisight-training/run --data /tmp/polisight-training/data
```

The synthetic generator plants a gain in months in work that differs by profile, a
selection on recorded characteristics, and a gap that no file records. The designs
therefore disagree, which is the point of the demonstration: on real data nobody knows
which assumption holds.
