# PoliSight

[Français](README.fr.md)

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

The seven milestones of the specification (`docs/SPEC.md`, section 11) are
built: the data preparation engine, two study packs, synthetic data
generators, the analysis (segmentation, atypical cases, cohorts, topics) with
its findings store, the disclosure gate, the reports in English and French
(HTML, Word, PDF), an optional local language-model layer, the web application
with roles, expert review, run comparison and an audit log, the packaging
(container image, Compose file, offline bundle), and a separate module that
prepares an impact evaluation. No version is released yet, and the
replication on the data of the thesis is still to be reported by the author.
`docs/PROGRESS.md` says where the work stands.

## See it in two minutes

With Python 3.11 to 3.13 and Node 20 or later, on synthetic data only:

```bash
pip install -e ".[web]"
```

```bash
cd web && npm ci && npm run build && cd ..
```

```bash
polisight demo
```

The command writes synthetic data, creates four accounts (`admin`, `analyst`,
`reviewer`, `decider`), prints their password once, runs a first study and
serves the application on `http://127.0.0.1:8000`. Sign in as `reviewer` to
decide on the findings and sign off, then as `decider` to see what a
decision-maker receives. Everything lives under `~/.polisight-demo`; delete
that directory to start again.

## Install on a server

```bash
mkdir -p secrets && (umask 077 && python3 -c "import secrets; print(secrets.token_urlsafe(32))" > secrets/db_password.txt)
```

```bash
POLISIGHT_DATA_DIR=/srv/polisight-data docker compose up -d --build
```

```bash
docker compose exec app polisight admin create-user --home /var/lib/polisight --username admin --role administrator
```

The stack is the application and its PostgreSQL database, published on this
machine only. `docs/ADMIN_GUIDE.md` covers TLS, the installation on a server
without internet access (`tools/build_offline_bundle.py`), backups, upgrades
and the audit log. `docs/USER_GUIDE.md` follows a study role by role.

## The command line, step by step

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

## Optional: drafts written by a local model

Reports need no language model. If the organisation runs one on its own
network (Ollama, llama.cpp server, vLLM), PoliSight can ask it to draft
insights, implications, recommendations and questions for experts from the
released findings. The model receives aggregates only. Its answers are checked
(every figure against the evidence, every claim against a finding, causal and
labelling wording) and stay drafts until a reviewer accepts them. A server
outside the network, or a model tag that routes to a hosted service, is
refused. `docs/LLM.md` explains the set-up, including how to install model
weights without internet access.

To try it without a model, start the stub server in one terminal:

```bash
polisight llm stub --port 11435
```

and in another:

```bash
polisight llm draft --pack packs/dz_startup_label --run /tmp/polisight-demo/run --base-url http://127.0.0.1:11435/v1 --model stub --include-candidates
```

## The web application

It needs the `web` extra and Node 20 or later to build the interface once.

```bash
pip install -e ".[web]"
```

```bash
cd web && npm ci && npm run build && cd ..
```

Create a first account (the password is prompted, 12 characters or more), then
start the server. The instance directory holds the database, the runs and the
vaults: keep it outside the repository.

```bash
polisight admin create-user --home /tmp/polisight-home --username admin --role administrator
```

```bash
polisight serve --home /tmp/polisight-home --packs packs --data-root /tmp/polisight-demo
```

Open `http://127.0.0.1:8000`. The administrator creates the other accounts.
An analyst creates a study from a pack and a directory of source files under a
data root (here `/tmp/polisight-demo/data`), and starts a run. A reviewer
names, accepts or rejects each finding and signs off. A decision-maker then
sees the validated findings and the accepted texts, and nothing else.
Every access is written to an append-only audit log.

The server listens on this machine only unless `--host` says otherwise, and
the interface loads nothing from another host.

## Preparing an impact evaluation

PoliSight's analysis makes no causal claim. A separate module says what a
later impact evaluation would need and what the study already has: segments
to stratify on, a calendar of cohorts, a comparison pool, an outcome observed
after entry.

```bash
polisight counterfactual --pack packs/training_jobseekers --run /tmp/polisight-training/run --data /tmp/polisight-training/data
```

When a study pack declares a comparison pool (applicants who did not enter,
for example) and an outcome observed after entry for both groups, the module
also computes a matched comparison and, with the same outcome before entry, a
difference in differences. Each figure comes with the assumptions it needs,
and none of them can be verified with the data. The output is written apart
(`counterfactual/` in the run), under its own label, and never enters the
findings, the reports or the input of a language model. In the web
application it is a separate tab for analysts and reviewers.

The case of the thesis has no comparison pool: for it, the module lists what
is missing and produces no estimate.

## Real data

Real data stay outside this repository, always. Pass their directory with
`--data`. Commands print aggregate results only: counts, shapes, pass or fail.

## Study packs

Everything specific to a policy is in a study pack (`packs/`): sources, column
headers, cleaning rules, mapping tables, linkage, variables. The engine holds
none of it. A pack is declarative and carries no code.

Two packs are shipped. `dz_startup_label` is the case of the thesis: firms,
four Excel registers, text in French and Arabic. `training_jobseekers` is a
fictional second case: individuals, CSV files, text in English. It
exists to show, and to test, that a new case needs a new pack and no change to
the engine.

## Contributing

See `CONTRIBUTING.md` and `CODE_OF_CONDUCT.md`. Never attach real data to an
issue. Security reports are private (`SECURITY.md`). To cite the software:
`CITATION.cff`.

## Licence

Code: MIT (`LICENSE`). Documentation: CC BY 4.0. The material under
`reference/replication_package/` keeps its own licence file.
