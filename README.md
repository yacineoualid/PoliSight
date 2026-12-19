# PoliSight

PoliSight turns the administrative records of a public support programme into
a documented picture of its beneficiaries: who they are, how they group, which
cases are atypical, how entry cohorts change. It implements the method of a
doctoral thesis on unsupervised learning for public policy evaluation
(`docs/METHOD.md`).

It runs on the organisation's own machines. No data leaves the network.

PoliSight describes structure. It does not estimate the causal effect of a
policy, it does not score or label individual units, and its segments are not
administrative categories.

## Status

Under construction. Milestone 3 of 7 (`docs/SPEC.md`, section 11): the data
preparation engine, a first study pack, a synthetic data generator, the
analysis (segmentation, atypical cases, cohorts, topics) with its findings
store, the disclosure gate and the reports in English and French (HTML, Word,
PDF). The local LLM layer and the web application come next.
`docs/PROGRESS.md` says where the work stands.

## Try it on synthetic data

```bash
pip install -e ".[dev]"
```

```bash
polisight synth --pack dz_startup_label --out /tmp/polisight-demo/data
```

```bash
polisight prepare --pack packs/dz_startup_label --data /tmp/polisight-demo/data --out /tmp/polisight-demo/run --vault /tmp/polisight-demo/vault --audit
```

```bash
polisight analyse --pack packs/dz_startup_label --run /tmp/polisight-demo/run
```

```bash
polisight report --pack packs/dz_startup_label --run /tmp/polisight-demo/run
```

The run directory holds the journal of every transformation, the quality
audit, the variable dictionary, the pseudonymised study table and the analysis
matrices, then the aggregate results of the analysis (`results/`) and the
findings with their four filters (`findings.json`). Every finding is a
candidate until a reviewer decides. `exports/` holds what may leave the
analysis store: tables that passed the disclosure gate, the findings, the
reports and a manifest with the hash of every file. No figure there rests on
fewer than five units. The vault holds the encrypted correspondence table and its key; keep
it apart from the run directory.

## Real data

Real data stay outside this repository, always. Pass their directory with
`--data`. Commands print aggregate results only: counts, shapes, pass or fail.

## Study packs

Everything specific to a policy is in a study pack (`packs/`): sources, column
headers, cleaning rules, mapping tables, linkage, variables. The engine holds
none of it. A pack is declarative and carries no code.

## Licence

Code: MIT (`LICENSE`). Documentation: CC BY 4.0. The material under
`reference/replication_package/` keeps its own licence file.
