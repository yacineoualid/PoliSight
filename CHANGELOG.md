# Changelog

All notable changes to PoliSight are listed here. The format follows Keep a
Changelog; versions follow semantic versioning once the first release is
tagged. Until then everything is under "Unreleased".

## Unreleased

### Documentation

- French versions of the administrator and user guides.
- README rewritten in English and French: objectives, features, guarantees
  and their tests, documentation index, screenshots of synthetic data.

### Milestone 7: counterfactual-readiness module

- `polisight counterfactual` and a separate tab: what an impact evaluation
  needs and what the study has (stratification by segment, cohort calendar,
  comparison pool, outcomes).
- When a pack declares a comparison pool and an outcome after entry: matched
  comparison and difference in differences, each with its stated assumptions,
  a balance table and figures by segment.
- Outputs are written apart, labelled, and never enter findings, exports,
  reports or the input of a language model.
- The second study pack declares a waiting list and an employment outcome;
  its synthetic generator plants a known gain.

### Milestone 6: packaging and a second study pack

- Second study pack, `training_jobseekers` (individuals, CSV sources, English
  text), with its synthetic generator. It runs with the same engine.
- Reports are written again after the expert review, from the reviewed
  findings and the accepted texts; decision-makers can download them.
- `polisight demo`: a single-machine demonstration on synthetic data.
- Container image, Compose file with PostgreSQL, offline bundle builder,
  smoke test, runtime lock file.
- The database records its schema version; a database written by a newer
  version is refused.
- The built interface ships inside the wheel and the image.
- Administrator and user guides, French README, contributing guide, code of
  conduct, issue and pull request templates, licence check of dependencies.
- Fixed: anomaly detection stopped on a segment smaller than its neighbourhood
  size; such a segment is now reported as not examined. A finding about
  several languages was raised for single-language text.

### Milestone 5: web application

- Server (FastAPI), database (SQLite or PostgreSQL), job queue, roles,
  expert review with sign-off, run comparison, append-only audit log.
- Interface in English and French, with its own charts and no foreign address.

### Milestone 4: local language-model layer

- Egress guard, stub server, prompts, guardrails on generated text, review of
  drafts, evaluation harness against a gold file.

### Milestone 3: disclosure gate and reports

- Minimum cell rule with complementary suppression, exports with a manifest,
  independent scan, reports in English and French (HTML, Word, PDF).

### Milestone 2: analysis

- Segmentation with stability and triangulation, atypical cases, cohorts,
  topics, findings with four validation filters.

### Milestone 1: engine core

- Study packs, data preparation with journal, linkage, vault and
  pseudonymisation, synthetic data, replication mode checked against the
  unchanged thesis scripts.
