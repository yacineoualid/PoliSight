# Study pack: randomised trial of a tax reminder letter (fictional)

Half of the self-employed taxpayers of each tax office, drawn by lot, are sent a reminder.
Some letters are not delivered. Nothing in it describes a real trial, and there are no real
data behind it.

| Source | File | Content |
|---|---|---|
| `trial_register` | `letter_trial_register.csv` | one row per taxpayer: profile before the draw, drawn or not, delivered or not, filed on time, days after the deadline |

```bash
polisight synth --pack reminder_letter_trial --out /tmp/polisight-letters/data --units 2000
```

```bash
polisight prepare --pack packs/reminder_letter_trial --data /tmp/polisight-letters/data --out /tmp/polisight-letters/run --vault /tmp/polisight-letters/vault
```

```bash
polisight analyse --pack packs/reminder_letter_trial --run /tmp/polisight-letters/run
```

```bash
polisight plan draft --pack packs/reminder_letter_trial --out /tmp/polisight-letters/plan.yaml
```

```bash
polisight plan lock --pack packs/reminder_letter_trial --plan /tmp/polisight-letters/plan.yaml --out /tmp/polisight-letters/plan.lock.json --by analyst
```

```bash
polisight run --pack packs/reminder_letter_trial --run /tmp/polisight-letters/run --plan-lock /tmp/polisight-letters/plan.lock.json --method impact.experiment
```

```bash
polisight report --pack packs/reminder_letter_trial --run /tmp/polisight-letters/run
```
