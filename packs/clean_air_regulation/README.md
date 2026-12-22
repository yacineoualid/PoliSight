# Study pack: clean-air regulation in selected districts (fictional)

A third case, written to show that a study does not need a list of beneficiaries. The
policy is a rule that applies to places. Nothing in it describes a real regulation, and
there are no real data behind it.

| Dataset | Shape | File | Content |
|---|---|---|---|
| `air_by_district` | place panel, public aggregate | `air_quality_yearbook.csv` | one row per district and year: annual mean of particulate matter, inhabitants, vehicles, first year under the regulation |
| `national_air` | time series, public aggregate | `national_bulletin.csv` | national monthly mean |
| `decree_texts` | document corpus | `decree_2021_14.txt` | the decree; located at preparation, read from the milestone that builds the evidence library |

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
evaluation matrix with the questions that cannot be answered yet. The impact designs
for this pack (synthetic control, difference in differences on places, interrupted time
series) arrive in a later milestone.
