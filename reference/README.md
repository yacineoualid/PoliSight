# Reference material

Everything in this directory is input to PoliSight, not part of it. Nothing here is edited by hand after the initial commit.

| Path | Content | Licence | Status |
|---|---|---|---|
| `replication_package/` | Replication package of the thesis: code, processing documentation, aggregate outputs, figures | Code MIT, documentation and outputs CC BY 4.0 (see its `LICENSE` and `README.md`) | Committed unchanged from `replication_package.zip` (22 files). Ground truth for algorithms and parameters. |
| `schemas/` | Templates of the source spreadsheets | Structure only, no data | Sheet names only. The header rows are missing: see `schemas/README.md`. |
| `published_values.yaml` | Published aggregate values that the replication command and the LLM evaluation harness compare against | CC BY 4.0 | Transcribed in session 1 from the project brief, the package and the thesis. |
| `gold/` | Expected insights, implications, recommendations and limits for the LLM evaluation harness | CC BY 4.0 | Extracted in session 1 from thesis chapters 6 and 7 and the general conclusion. |

Not committed, by decision of the project brief: the thesis manuscript, the article and their figure files. `docs/METHOD.md` restates the method in full so that no later session needs them.

No file in this directory contains unit-level data. `tools/check_data_files.py` verifies in CI that data files exist only here and in the directories reserved for synthetic data.
