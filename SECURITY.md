# Security policy

PoliSight processes administrative records about firms and people. Its design
rules are that no data leaves the organisation's network and that no
unit-level information reaches a reader who is not an analyst.

## Reporting a vulnerability

Please report privately, through GitHub's "Report a vulnerability" form on the
Security tab of this repository. Do not open a public issue for a
vulnerability. You should receive an answer within ten working days.

Never include real data in a report: no rows, names, identifiers or free text
from an administrative source. A synthetic dataset from `polisight synth`
reproduces the structure of the supported sources and is enough to show a
problem.

## What counts as a vulnerability

- any path by which data, prompts or results could leave the local network;
- any output (table, chart, export, log, error message, LLM input) that shows
  a unit, a direct identifier, or a cell under the minimum size;
- any way to read the correspondence table without the vault key;
- the usual classes: injection, authentication or authorisation bypass,
  unsafe deserialisation, dependency vulnerabilities.

## Supported versions

Until the first release, only the `main` branch is supported.
