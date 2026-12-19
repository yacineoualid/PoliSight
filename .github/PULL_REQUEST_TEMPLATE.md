## What this changes

<!-- One topic per pull request. Say what and why in a few lines. -->

## Evidence

<!-- The commands you ran and their output. Evidence, not statements. -->

```
python tools/check_data_files.py
ruff check .
mypy
pytest
```

## Checklist

- [ ] No real data anywhere in this pull request (code, tests, screenshots, logs).
- [ ] Nothing here opens a connection outside the local network.
- [ ] Every new table, chart, export or model input respects the minimum cell size.
- [ ] No wording that labels a unit, presents a segment as an administrative category, or reads as a causal effect.
- [ ] Nothing specific to one policy was added to the engine (it belongs in a study pack).
- [ ] Tests added or updated; documentation updated (`docs/SPEC.md` for a method change, `docs/DEPENDENCIES.md` for a dependency).
- [ ] Interface and report strings exist in English and French.
