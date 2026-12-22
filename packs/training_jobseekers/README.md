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
| comparison pool | `waiting_list.csv` | applicants who did not enter, without names or numbers; read only by the design advisor and the impact designs, never stored |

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

Ask which designs the data allow, then lock the plan the pack proposes and run it:

```bash
polisight advise --pack packs/training_jobseekers --run /tmp/polisight-training/run --data /tmp/polisight-training/data
```

```bash
polisight plan draft --pack packs/training_jobseekers --out /tmp/polisight-training/plan.yaml
```

```bash
polisight plan lock --pack packs/training_jobseekers --plan /tmp/polisight-training/plan.yaml --out /tmp/polisight-training/plan.lock.json --by analyst
```

```bash
polisight run --pack packs/training_jobseekers --run /tmp/polisight-training/run --plan-lock /tmp/polisight-training/plan.lock.json --method impact.did impact.matching --data /tmp/polisight-training/data
```

```bash
polisight report --pack packs/training_jobseekers --run /tmp/polisight-training/run
```

The synthetic generator plants a gain in months in work that differs by profile, a
selection on recorded characteristics, and a gap that no file records. The two designs
therefore disagree, which is the point of the demonstration: the difference in
differences removes a gap that is constant over time, matching cannot. On real data
nobody knows which assumption holds.
