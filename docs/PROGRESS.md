# Progress

## Done

Session 1 (specification): approved by the author. Pull request 1.

Milestone 1 (engine core)

- `src/polisight/core`: study-pack schema and loader, journal and audit, run registry.
- `src/polisight/prep`: ingestion with whitelist, closed vocabulary of cleaning and derivation operations, linkage with review queue, vault and pseudonymisation, encoding plug-in, spaces, attrition report, pipeline runner with product and replication modes.
- `packs/dz_startup_label`: the Algerian study pack.
- `src/polisight/synth`: synthetic generator for that pack, with the defects of the real files and a planted structure.
- CLI: `polisight synth`, `polisight prepare`, `polisight replicate` (preparation targets).
- Tests: 51, including the oracle (identical to the unchanged thesis script on synthetic data) and determinism. Run on Python 3.11 and 3.13 with the locked versions.
- Project files: `pyproject.toml`, `requirements.lock`, CI workflow, `README.md`, `LICENSE`, `SECURITY.md`, `CITATION.cff`, `docs/DEPENDENCIES.md`.
- Decisions that differ from the specification sketch: `docs/SPEC.md` section 14.

Milestone 2 (analysis)

- `src/polisight/analysis`: k-selection table, stability under resampling (with a held-out figure), triangulation of three methods, robustness on principal components, borderline units, profiles on original variables, anomaly detection inside segments with two-of-three concordance, sensitivity band and artefact report, cohort composition with stock against flow, survival signal by cohort, selection contrast, topic model with language detection and comparison with the official nomenclature, projection for inspection.
- `src/polisight/findings`, `src/polisight/validation`: findings with statistics, four filters, evaluation functions, limits, provenance; minimum cell applied to every statistic; rejected structures kept.
- CLI: `polisight analyse`; `polisight replicate` now covers preparation and analysis (`--preparation-only` for the short table).
- Tests: 97. The analysis oracle compares replication mode with the four unchanged `ch6_*.py` scripts on synthetic data: identical. Determinism now covers preparation and analysis.
- Dependencies added: scikit-learn, scipy (runtime); umap-learn (optional extra); matplotlib and umap-learn in development, because the thesis scripts import them.
- Decisions: `docs/SPEC.md` section 15.

Recovery of the planted structure on synthetic data (700 units, product mode, `test_planted_structure_recovered`):

- Retained k is 4 (stability 0.999), although five profiles are planted. ARI between planted profiles and segments is 0.16: the profiles overlap by construction (mean silhouette 0.13) and the segments follow the variables that separate best (region, sector). The two profiles planted on opposite sides never share a segment.
- Accumulators of instruments: 5 of 8 flagged as atypical, against 3 % of the other units.
- Extreme growth pairs: 2 of 2 flagged in the documented space, 0 of 2 in the full space (growth is not a variable of the full space).
- Rising topic: found as the only steady rise across complete cohorts.

To decide: whether the synthetic generator should plant profiles that separate more clearly, so that the demonstration study shows five segments. The engine is unchanged either way.

Milestone 3 (disclosure gate and reports)

- `src/polisight/disclosure`: the gate (`protect`: merging of small categories, primary, complement and secondary suppression, quantile rule, dependent statistics), the export step (20 tables, findings, manifest with hashes) and an independent scan of the finished exports.
- `src/polisight/reports`: a report built once per language (English, French) from the exports and rendered to HTML (one self-contained file), Word and PDF, with a methods annex. No language model is involved.
- CLI: `polisight report --pack <pack> --run <run> [--lang en fr] [--format html docx pdf]`.
- Changes to milestone 2 code: a finding's sentence is withheld when a figure it states is withheld; the structure sentence follows the robustness filter; limits have French wording.
- Tests: 152. `pytest -m disclosure` (43 tests) scans every export, on the demonstration study and on a population of 120 units where most cells are small.
- Dependencies added: python-docx (runtime); weasyprint (optional extra `pdf`).
- Decisions: `docs/SPEC.md` section 16.

Known limits, stated in section 16: the gate protects each table and its named totals but does not search for combinations across different tables (M3-9); PDF output is not byte-identical across runs (M3-12); Word reports have no figures (M3-10); numbers use a decimal point in French too (M3-11).

Milestone 4 (local language-model layer)

- `src/polisight/llm`: egress guard (`egress`), client of OpenAI-compatible servers without SDK (`client`), evidence packs built from `exports/findings.json` (`evidence`), versioned prompts (`prompts/`), output schemas (`schema`), number reader (`numbers`), wording linter in English, French and Arabic (`lint`), guardrails (`guardrails`), generation with one repair then fallback, drafts and review (`generate`), stub server (`stub`), evaluation harness (`eval`), server check (`doctor`).
- CLI: `polisight llm doctor | draft | review | eval | stub`. All print counts and identifiers, never generated text (except `eval --show-text`).
- Pack: `llm.policy_terms` and `llm.unit_nouns` (vocabulary of the case for the wording rules).
- `tools/build_gold_evidence.py` writes `reference/gold/dz_startup_label.evidence.yaml` from the public aggregate outputs and the published values, under the minimum cell rule.
- Tests: 177 (25 new). `pytest -m guardrails` (18 tests), `pytest -m no_egress` (also run by CI inside a loopback-only network namespace), and evidence packs added to `pytest -m disclosure`.
- No dependency added.
- Administrator and reviewer notes: `docs/LLM.md`. Decisions: `docs/SPEC.md` section 17.

Not delivered in milestone 4, with reasons in section 17: the start-up check that Ollama cloud features are disabled (no API exposes it; `llm doctor` prints the remedy, M4-3); the `setup_suggestion` task (needs the study set-up step of milestone 5, M4-8); accepted drafts are not yet inserted in reports (review screen and audit log are milestone 5, M4-16); generation in Arabic (M4-22).

To decide (M4-18): the minimum cell rule withholds from the harness evidence four published figures, among them the +190 % median growth of the 7 atypical cases of the documented space, which gold points I10 and C4 expect. Either the rule stays as it is and those gold points drop the figure, or the author states that this figure may be shown.

## Waiting for the author

Two commands on the real data and one on the model server. None prints anything at unit level.

1. Replication table (milestone 2, still to be pasted back):

It prints a pass/fail table of aggregates and the library versions; counts under five print as `<5` and statistics on such counts as `withheld`; nothing at unit level:

```bash
polisight replicate --pack packs/dz_startup_label --data <directory of the four source files, outside the repository>
```

Expected: the preparation targets of milestone 1, then the k-selection table, stability, segment sizes and profiles, silhouettes, agreement between methods, anomalies by segment, sensitivity band, anomaly profile, second space, cohort composition and topic terms. It judges 223 targets and reports 8 for information. Paste the table back. It takes under a minute.

Differences are reported, not tuned away. Likely sources if some rows fail: library versions (Q13), and the mixture figures (quirk A2).

2. Report and disclosure scan. It prints counts of tables, cells withheld, file hashes and PASS or FAIL. The reports stay on your machine, under `exports/` of the run; do not commit them.

```bash
polisight prepare --pack packs/dz_startup_label --data <data directory> --out <run directory> --vault <vault directory>
```

```bash
polisight analyse --pack packs/dz_startup_label --run <run directory>
```

```bash
polisight report --pack packs/dz_startup_label --run <run directory>
```

Paste back the output of the last command, and say whether the report reads correctly.

## Next

Milestone 4: local LLM layer (egress guard, client, evidence packs built from `exports/findings.json`, prompts, guardrails, stub server, evaluation harness, `polisight llm doctor`).

3. Evaluation harness on real Gemma (milestone 4). No restricted data are involved: the evidence is the public aggregate file. On the machine of the model server, first:

```bash
polisight llm doctor --base-url http://localhost:11434/v1 --model <local gemma tag>
```

then, if it ends with `usable by PoliSight: YES`:

```bash
polisight llm eval --pack packs/dz_startup_label --gold reference/gold/dz_startup_label.gold.yaml --base-url http://localhost:11434/v1 --model <local gemma tag> --out <directory outside the repository>
```

Paste back both outputs. The second prints one table (coverage by family, schema validity, unverifiable figures, causal sentences, repairs, fallbacks) and the library versions; it prints no generated text. The texts are written to `<directory>/eval_texts.md` for reading, next to each gold point. Add `--context-tokens <n>` if the server runs with a window larger than 8,192 tokens (`OLLAMA_CONTEXT_LENGTH`), and `--lang fr` for a French run.

## Next

Milestone 5: web application, roles, audit log, expert review workspace (findings and drafts), run comparison.

## Open questions

Full list: `docs/SPEC.md` section 13.

- Q1: the header-only templates are empty. The pack requires only the headers known from the scripts; the two application-file fields of B2 are found by pattern.
- Q4: Zenodo DOI for `CITATION.cff`.
- Q9: cohort counts sum to 1,137; the replication table reports the counts found.
- Q13: library versions that produced the published numbers; the replication table prints the ones in use.
- The repository's default branch is still the session-1 branch; the author sets it to `main`.
