# Source-file templates

These workbooks describe the structure of the restricted source files of the Algerian start-up study. They were produced by the author's `make_header_templates.py` and contain no data rows.

## What was received

Eight uploads, of which three were byte-different copies with identical worksheet content. Five unique templates are kept:

| Template | Source role in the thesis pipeline | Sheets |
|---|---|---|
| `Copie_de_listes_labellisés_startupsinnovincub_version_4__headers_only.xlsx` | B1, consolidated registry (version of 25 June 2025) | `liste des startups`, `liste startup renouvellement`, `liste complete pro-innovant `, `liste complete des incubateurs `, `Liste incubateurs renew`, `Liste Scale up`, `Exoneration`, `Stat`, `Actualise le 25,06,2025`, `Sheet1` |
| `statistique_ministère__headers_only.xlsx` | B2, application register | `liste des startups`, `Feuil4`, `Feuil5`, `Feuil6`, `Feuil7`, `Feuil2`, `DBD Globale ` |
| `Copie_de_point_de_situation_actualisé_Clean__headers_only.xlsx` | B3, Algerian Startup Fund portfolio | `Feuil1` |
| `STARTUPS_1__headers_only.xlsx` | B4, financial statements | `Feuil1`, `Feuil2`, `Feuil3` |
| `listes_labellisés_startupsinnovincub_VFINALE_V2_3__headers_only.xlsx` | Earlier version of B1, not read by the thesis pipeline | `liste des startups`, `liste complete pro-innovant `, `liste complete des incubateurs `, `Exoneration`, `Stat` |

Sheet names are reproduced exactly, trailing spaces included (`DBD Globale `, `liste complete pro-innovant `). The pipeline depends on them.

## Known defect: the templates hold sheet names only

Every sheet in every template is empty: zero header cells, declared range `A1:A1`. `HEADER_TEMPLATES_MANIFEST.md` shows why. The generator has a list of known files that tells it how many header rows to copy; the real files are named with spaces (`STARTUPS 1.xlsx`) and the list uses underscores (`STARTUPS_1.xlsx`), so every file fell through to `--header-rows 0`. The manifest also has no section for `statistique_ministère`, although a template for it exists.

Consequences:

- The templates confirm workbook and sheet names and nothing else. Column headers, the two-level header of B4, and the "declared range" that documents the ghost columns of B1 are absent.
- The only column headers known to this repository are the ones the thesis scripts rename or test for. They are listed in `docs/SPEC.md`, section 6.1.
- This is recorded as open question Q1 in `docs/SPEC.md`. Regenerated templates replace these files in place; `tools/check_data_files.py` accepts at most six non-empty rows per sheet.

## Verification performed in session 1

Every cell of every sheet was enumerated with openpyxl: no values, no comments, no data validations, no defined names, no hidden sheets. Workbook properties carry only `openpyxl` as creator.
