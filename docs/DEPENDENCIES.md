# Dependencies

Direct dependencies, with the version pinned in `requirements.lock` and their
licence. All are open source and compatible with the MIT licence of PoliSight.
Transitive dependencies are pinned, with hashes, in the same lock file.

| Package | Locked version | Licence | Use |
|---|---|---|---|
| pandas | 3.1.2 | BSD-3-Clause | runtime |
| numpy | 2.4.6 (Python 3.11), 2.5.5 (3.12+) | BSD-3-Clause | runtime |
| openpyxl | 3.1.5 | MIT | runtime |
| pyyaml | 6.0.5 | MIT | runtime |
| pydantic | 2.14.4 | MIT | runtime |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | runtime |
| scikit-learn | 1.9.1 (Python 3.11), 1.10.0 (3.12+) | BSD-3-Clause | runtime |
| scipy | 1.17.1 (Python 3.11), 1.18.1 (3.12+) | BSD-3-Clause | runtime |
| python-docx | 1.2.0 | MIT | runtime: Word reports |
| weasyprint | 70.0 | BSD-3-Clause | optional (`pip install .[pdf]`): PDF reports; needs Pango on the system |
| umap-learn | 0.6.0 | BSD-3-Clause | optional (`pip install .[umap]`), development |
| matplotlib | 3.11.2 | PSF-based (BSD-compatible) | development: imported by the thesis scripts that the oracle tests run |
| pytest | 9.2.0 | MIT | development |
| ruff | 0.17.8 | MIT | development |
| mypy | 2.5.0 | MIT | development |

The language-model layer adds no dependency: its client is the standard
library's `http.client` behind the egress guard, and no vendor SDK is used.

Rules for adding a dependency: an open-source licence on the list above (MIT,
BSD, Apache-2.0, or equivalent permissive terms); no network call at run time;
an entry in this table; a regenerated lock file:

```bash
uv pip compile pyproject.toml --extra dev --extra pdf --universal --python-version 3.11 --generate-hashes -o requirements.lock
```

A CI check on licences is planned with the packaging milestone; until then this
table is maintained by hand.
