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
| statsmodels | 0.15.0 | BSD-3-Clause | runtime: regression, logistic model, robust and clustered errors, correction for multiple tests in the impact designs. Brings patsy (BSD), formulaic, interface-meta (MIT) and wrapt (BSD) |
| python-docx | 1.2.0 | MIT | runtime: Word reports, reading of Word documents |
| pypdf | 7.4.2 | BSD-3-Clause | optional (`pip install .[library]`): text of PDF documents; no dependency of its own |
| pyreadstat | 1.3.9 | Apache-2.0 | optional (`pip install .[formats]`): files of Stata and SPSS, with their labels and their declared missing values. Holds ReadStat (MIT), compiled; brings narwhals (MIT), already there |
| xlrd | 2.0.2 | BSD-3-Clause | optional (`formats`): workbooks of Excel 97 |
| fastparquet | 2026.11.0 | Apache-2.0 | optional (`formats`): Parquet files. Brings cramjam (MIT), compiled, and fsspec (BSD-3-Clause), whose remote file systems are not used: only a path of this computer is given |
| weasyprint | 70.0 | BSD-3-Clause | optional (`pip install .[pdf]`): PDF reports; needs Pango on the system |
| umap-learn | 0.6.0 | BSD-3-Clause | optional (`pip install .[umap]`), development |
| matplotlib | 3.11.2 | PSF-based (BSD-compatible) | development: imported by the thesis scripts that the oracle tests run |
| fastapi | 0.168.3 | MIT | optional (`pip install .[web]`): web application |
| uvicorn | 0.58.0 | BSD-3-Clause | optional (`web`): the server process |
| sqlalchemy | 2.1.10 | MIT | optional (`web`): accounts, studies, jobs and audit log (SQLite or PostgreSQL) |
| psycopg (binary) | 3.3.10 | LGPL-3.0-only | optional (`pip install .[postgres]`): PostgreSQL driver of the Compose set-up. Used unmodified through its public interface; the only dependency outside the permissive families, recorded as an exception in `tools/check_licences.py` |
| xlwt | 1.3.0 | BSD-3-Clause | development: writes the Excel 97 file of a test |
| httpx | 0.29.0 | BSD-3-Clause | development: client of the API tests; never used by the application |
| pytest | 9.2.0 | MIT | development |
| ruff | 0.17.8 | MIT | development |
| mypy | 2.5.0 | MIT | development |

The language-model layer adds no dependency: its client is the standard
library's `http.client` behind the egress guard, and no vendor SDK is used.

The web interface (`web/`) is built with Node and pinned by `web/package-lock.json`:

| Package | Locked version | Licence | Use |
|---|---|---|---|
| react, react-dom | 19.3.1 | MIT | runtime of the interface (bundled into the build) |
| vite | 6.4.6 | MIT | build |
| @vitejs/plugin-react | 4.7.0 | MIT | build |
| typescript | 5.9.3 | Apache-2.0 | build: type checking |
| playwright | 1.63.0 | Apache-2.0 | development: end-to-end browser test (`web/e2e/package-lock.json`) |

The interface uses no component, routing or chart library and no web font: charts
are SVG drawn by the application, and the bundle contains no address of another
host (`tests/test_web.py` scans it). The built bundle is not committed.

Rules for adding a dependency: an open-source licence on the list above (MIT,
BSD, Apache-2.0, or equivalent permissive terms); no network call at run time;
an entry in this table; a regenerated lock file:

```bash
uv pip compile pyproject.toml --extra dev --extra pdf --extra library --extra formats --extra web --extra postgres --universal --python-version 3.11 --generate-hashes -o requirements.lock
```

```bash
uv pip compile pyproject.toml --extra pdf --extra library --extra formats --extra web --extra postgres --universal --python-version 3.11 --generate-hashes -c requirements.lock -o requirements-runtime.lock
```

`requirements-runtime.lock` is what the container image and the offline bundle
install: the same versions as the full lock, without the test tools. A test
checks that it is a subset.

`requirements-personal.lock` is what the installer for one computer holds: the application, without PostgreSQL
and without the PDF library, which Windows does not have.

```bash
uv pip compile pyproject.toml --extra library --extra formats --extra web --universal --python-version 3.11 --generate-hashes -c requirements.lock -o requirements-personal.lock
```

The installer for Windows also holds the embeddable Python of python.org (PSF licence; version, address and
SHA-256 in `installer/windows/python.json`). It is compiled with Inno Setup 6, a build tool: only its
installation and removal program is distributed, under the Inno Setup licence, which allows it.

The assistant of the language model (`polisight setup`) brings two things that PoliSight does not distribute. The
person downloads them from their publishers, after reading their licence. Versions, sizes and SHA-256 are in
`src/polisight/setup/models.yaml`, written by `tools/record_models.py`:

| What | Version | Licence | From |
|---|---|---|---|
| Ollama, the engine (Windows, without the parts for graphics cards) | 0.40.25 | MIT | github.com/ollama |
| Gemma 4 E4B and E2B, instruction-tuned, 4 bits (without the part that reads images) | `gemma4:e4b-it-qat`, `gemma4:e2b-it-qat` | Apache-2.0 | registry.ollama.ai |

The licence of every locked package is checked in CI:

```bash
python tools/check_licences.py requirements.lock
```

The impact estimators are written in the engine. They are compared with published
packages in one test file, which needs an environment of its own:

| Package | Locked version | Licence | Compared with |
|---|---|---|---|
| rdrobust | 2.1.2 | GPL-3.0-only | regression discontinuity: estimate, robust interval, bandwidth |
| rddensity | 3.0 | GPL-3.0-only | test of sorting around the cut-off |
| pyfixest | 0.70.1 | MIT | fixed effects, two-stage and cohort-by-period estimators |
| wildboottest | 0.3.2 | MIT | wild cluster bootstrap |
| pysyncon | 1.7.1 | MIT | weights of synthetic controls |

They are in `requirements-oracle.lock` only. They are never installed with PoliSight,
never in the container image or the offline bundle, and no code of theirs was copied.
pyfixest and pysyncon are left out of the run-time dependencies because of the packages
they bring (`docs/SPEC_PHASE2.md`, decisions M10b-1 and M11-1). To run the comparison:

```bash
python -m venv .oracle && .oracle/bin/pip install --require-hashes -r requirements-oracle.lock && .oracle/bin/pip install --no-deps -e .
```

```bash
POLISIGHT_REQUIRE_ORACLE=1 .oracle/bin/python -m pytest tests/test_oracle_impact.py
```

To regenerate that lock file:

```bash
uv pip compile pyproject.toml requirements-oracle.in --extra dev --universal --python-version 3.11 --generate-hashes -c requirements.lock -o requirements-oracle.lock
```

One transitive package deserves a note: `opentelemetry-api`, required by
FastAPI. It is the interface only. No exporter or SDK is installed, so nothing
is collected or sent; the no-egress test covers the web application.

The container images are `python:3.13-slim-bookworm`, `node:22-bookworm-slim`
(build stage only) and `postgres:17-alpine` (PostgreSQL licence).
