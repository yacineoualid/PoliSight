# Progress

## Done

Session 1 (specification, no product code)

- Attachments checked (`docs/SPEC.md` section 1). Replication package committed unchanged under `reference/replication_package/`; templates under `reference/schemas/`.
- `docs/METHOD.md`: the method restated in English with thesis section references.
- `reference/published_values.yaml`: replication targets. `reference/gold/dz_startup_label.gold.yaml`: gold file for the LLM evaluation harness.
- `docs/SPEC.md`: traceability matrix, architecture, schemas, script quirks, verification plan, open questions.
- Data-file guard: `.gitignore`, `tools/check_data_files.py`, CI workflow.
- `CLAUDE.md`.

## Next

Waiting for the author's review of the specification. Milestone 1 (engine core, `docs/SPEC.md` section 11) starts only after approval, on its own branch.

## Open questions

Full list with proposed defaults: `docs/SPEC.md` section 13. Those that need an answer before or during milestone 1:

- Q1: the header-only templates are empty (sheet names only). Regenerate with header rows.
- Q2: the remote repository was empty, with no `main` branch, when session 1 ended. A pull request needs a base branch, and the session may push only to its own branch. The session-1 work is on `claude/fervent-dirac-o2lnng`; the pull request is opened once the author creates `main` or allows the session to create it.
- Q3: repository visibility against the double-anonymised review of the article.
- Q4: Zenodo DOI for `CITATION.cff`.
- Q7: treatment of cells under five that appear in the public package.
- Q13: library versions that produced the published numbers.
