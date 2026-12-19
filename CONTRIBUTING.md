# Contributing

Thank you for considering a contribution. PoliSight processes administrative
records about firms and people, so a few rules come before the usual ones.

## Rules that are not negotiable

- **No real data, ever.** Not in an issue, a pull request, a test, a
  screenshot or a log. `polisight synth` writes synthetic files with the
  structure and the defects of the supported sources: use them to show a
  problem. `tools/check_data_files.py` rejects data files outside the two
  directories reserved for synthetic data and public aggregates.
- **Nothing leaves the network.** No hosted service, telemetry, CDN or runtime
  download, in the engine or in the interface. Model weights are never bundled.
- **Minimum cell size of five** on every table, chart, export and model input.
- **No verdict on a unit.** The software never labels a unit as fraudulent or
  as a failure, never presents a segment as an administrative category, and
  never presents a result as a causal effect.
- **Nothing case-specific in the engine.** Whatever belongs to one policy or
  one country goes in a study pack (`packs/`), which is declarative and holds
  no code. A test fails if a pack's vocabulary appears in the engine.

A contribution that breaks one of these is declined, whatever its other merits.

## Set up

```bash
pip install --require-hashes -r requirements.lock && pip install --no-deps -e .
```

```bash
cd web && npm ci && npm run build && cd ..
```

## Checks

```bash
python tools/check_data_files.py
```

```bash
ruff check .
```

```bash
mypy
```

```bash
pytest
```

All four run in CI on every pull request, with the browser test and the
container test. `docs/SPEC.md` section 10 says what each marker covers.

## Pull requests

- One topic per pull request, with tests. Say what you ran and paste the
  output: evidence, not statements.
- Code, comments and documentation are in English. Interface and report
  strings exist in English and French; a missing French string fails the build.
- A new dependency needs a permissive licence, no network call at run time, an
  entry in `docs/DEPENDENCIES.md` and regenerated lock files.
- A change to a method (a parameter, a threshold, a statistic) needs its
  reason in `docs/SPEC.md`. Parameters are never tuned to match a published
  number; differences are reported.

## A new study pack

Start from `packs/training_jobseekers`, the smaller of the two shipped packs.
A pack needs a synthetic generator under `src/polisight/synth/` so that it can
be tested and demonstrated without real data; `tests/test_generality.py` runs
every shipped pack end to end. If your sources need something the engine
cannot express, open an issue describing the need in general terms before
adding to the engine.

## Security

Report a vulnerability privately, as `SECURITY.md` describes. Do not open a
public issue for it.

## Licence

By contributing you agree that your contribution is released under the MIT
licence for code and CC BY 4.0 for documentation.
