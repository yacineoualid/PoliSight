# Study pack: clean-air regulation in selected districts (fictional)

A third case, written to show that a study does not need a list of beneficiaries. The
policy is a rule that applies to places. Nothing in it describes a real regulation, and
there are no real data behind it.

| Dataset | Shape | File | Content |
|---|---|---|---|
| `air_by_district` | place panel, public aggregate | `air_quality_yearbook.csv` | one row per district and year: annual mean of particulate matter, inhabitants, vehicles, first year under the regulation |
| `national_air` | time series, public aggregate | `national_bulletin.csv` | national monthly mean |
| `decree_texts` | document corpus | `decree_2021_14.txt` | the decree, read into the evidence library at preparation |

Write synthetic files and prepare the study:

```bash
polisight synth --pack clean_air_regulation --out /tmp/polisight-air/data --units 40
```

```bash
polisight prepare --pack packs/clean_air_regulation --data /tmp/polisight-air/data --out /tmp/polisight-air/run
```

```bash
polisight intake check --pack packs/clean_air_regulation
```

```bash
polisight run --pack packs/clean_air_regulation --run /tmp/polisight-air/run --method structure.exploratory
```

`--units` is the number of districts. The last command reports that the exploratory
structure is not applicable, because the study has no unit registry, and writes the
evaluation matrix.

Ask which designs the data allow, then lock the plan the pack proposes, run it and write
the report:

```bash
polisight advise --pack packs/clean_air_regulation --run /tmp/polisight-air/run
```

```bash
polisight plan draft --pack packs/clean_air_regulation --out /tmp/polisight-air/plan.yaml
```

```bash
polisight plan lock --pack packs/clean_air_regulation --plan /tmp/polisight-air/plan.yaml --out /tmp/polisight-air/plan.lock.json --by analyst
```

```bash
polisight run --pack packs/clean_air_regulation --run /tmp/polisight-air/run --plan-lock /tmp/polisight-air/plan.lock.json --method impact.did impact.synthetic_control impact.its
```

```bash
polisight report --pack packs/clean_air_regulation --run /tmp/polisight-air/run
```

The first two designs answer the same question on the districts, with different
assumptions: other districts as they are, or a weighted average that followed the
regulated ones before 2021. The third reads the national series, which has nothing to
be compared with but its own past. The generator plants a fall of 3 µg/m³ in the first
year and 4.5 afterwards in the regulated districts, and a quarter of it nationally.

## Asking the documents

The first question of the pack, what the decree requires, is answered from the decree. A
model server is needed; the stub that ships with PoliSight stands for one here. It only
matches words. In another terminal:

```bash
polisight llm stub --port 11435
```

Ask a question, then one that the decree does not answer:

```bash
polisight library ask --run /tmp/polisight-air/run --base-url http://127.0.0.1:11435/v1 --model stub --for EQ1 --question "Who carries out the controls?"
```

```bash
polisight library ask --run /tmp/polisight-air/run --base-url http://127.0.0.1:11435/v1 --model stub --for EQ1 --question "How many jobs were created?"
```

Keep the first answer, turn it into a finding for a reviewer, and write the report again:

```bash
polisight library keep --run /tmp/polisight-air/run --answer A-0001 --by analyst
```

```bash
polisight run --pack packs/clean_air_regulation --run /tmp/polisight-air/run --method library.documents
```

```bash
polisight report --pack packs/clean_air_regulation --run /tmp/polisight-air/run
```
