# Dependencies

Direct dependencies, with the version pinned in `requirements.lock` and their
licence. All are open source and compatible with the MIT licence of PoliSight.
Transitive dependencies are pinned, with hashes, in the same lock file.

| Package | Locked version | Licence | Use |
|---|---|---|---|
| pandas | 3.1.2 | BSD-3-Clause | runtime |
| numpy | 2.4.6 | BSD-3-Clause | runtime |
| openpyxl | 3.1.5 | MIT | runtime |
| pyyaml | 6.0.5 | MIT | runtime |
| pydantic | 2.14.4 | MIT | runtime |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | runtime |
| pytest | 9.2.0 | MIT | development |
| ruff | 0.17.8 | MIT | development |
| mypy | 2.5.0 | MIT | development |

Rules for adding a dependency: an open-source licence on the list above (MIT,
BSD, Apache-2.0, or equivalent permissive terms); no network call at run time;
an entry in this table; a regenerated lock file:

```bash
uv pip compile pyproject.toml --extra dev --universal --python-version 3.11 --generate-hashes -o requirements.lock
```

A CI check on licences is planned with the packaging milestone; until then this
table is maintained by hand.
