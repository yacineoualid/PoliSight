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

## Waiting for the author

One command on the real data, which prints a pass/fail table of aggregates and the library versions (nothing at unit level):

```bash
polisight replicate --pack packs/dz_startup_label --data <directory of the four source files, outside the repository>
```

Expected: 31 targets judged (matrix shapes, neutral cells, whitelist, corpus size, 24 audit checkpoints) and the cohort counts for information. Paste the table back.

## Next

Milestone 2 (analysis): segmentation, stability, triangulation, profiles, anomalies, dynamics, text, projection, selection contrast, four filters, findings store; full `polisight replicate`. The synthetic generator already plants five profiles, accumulators of instruments, extreme growth pairs and a rising topic for the recovery tests.

## Open questions

Full list: `docs/SPEC.md` section 13.

- Q1: the header-only templates are empty. The pack requires only the headers known from the scripts; the two application-file fields of B2 are found by pattern.
- Q4: Zenodo DOI for `CITATION.cff`.
- Q9: cohort counts sum to 1,137; the replication table reports the counts found.
- Q13: library versions that produced the published numbers; the replication table prints the ones in use.
- The repository's default branch is still the session-1 branch; the author sets it to `main`.
