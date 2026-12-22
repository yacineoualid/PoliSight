"""What a study with a unit registry has for an impact evaluation, and what is missing.

Six conditions, the segments that could stratify a comparison, and the calendar of entry
cohorts. Written in milestone 7 as a module of its own, part of the advisor since milestone
10b. It reads whether an outcome is recorded, never its values, so it needs no locked plan. A
declared comparison pool is read in memory and only counts leave this module.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from polisight.core.pack import Pack
from polisight.impact import cells
from polisight.prep.comparison import read_comparison

MIN_ARM = 30
Text = dict[str, str]

CONDITIONS: dict[str, Text] = {
    "stratification": {
        "en": "A segmentation that passed its filters, to stratify comparisons",
        "fr": "Une segmentation ayant passé ses filtres, pour stratifier les comparaisons"},
    "calendar": {
        "en": "A calendar of entry cohorts",
        "fr": "Un calendrier des cohortes d'entrée"},
    "comparison": {
        "en": "A comparison pool: units that applied and did not enter",
        "fr": "Un vivier de comparaison : des unités candidates qui ne sont pas entrées"},
    "outcome": {
        "en": "An outcome observed after entry, for both groups",
        "fr": "Un résultat observé après l'entrée, pour les deux groupes"},
    "baseline": {
        "en": "The same outcome observed before entry, for both groups",
        "fr": "Le même résultat observé avant l'entrée, pour les deux groupes"},
    "support": {
        "en": "Participants who have comparable units in the pool",
        "fr": "Des participants ayant des unités comparables dans le vivier"},
}
REASONS: dict[str, Text] = {
    "no_segmentation": {"en": "no segmentation was retained in this run",
                        "fr": "aucune segmentation n'a été retenue dans cette exécution"},
    "no_cohort": {"en": "the study pack declares no entry cohort",
                  "fr": "le pack d'étude ne déclare pas de cohorte d'entrée"},
    "not_declared": {"en": "the study pack declares none", "fr": "le pack d'étude n'en déclare pas"},
    "no_data_dir": {"en": "declared, but no data directory was given to read it",
                    "fr": "déclaré, mais aucun répertoire de données n'a été fourni pour le lire"},
    "file_missing": {"en": "declared, but its file is not in the data directory",
                     "fr": "déclaré, mais son fichier est absent du répertoire de données"},
    "too_few": {"en": "too few units with the information",
                "fr": "trop peu d'unités disposant de l'information"},
    "needs_comparison": {"en": "needs a comparison pool first",
                         "fr": "suppose d'abord un vivier de comparaison"},
}


def mask(counts: list[int], min_cell: int) -> list[int | None]:
    """Withhold small counts, and a second one when the first could be found by subtraction."""
    out: list[int | None] = [None if 0 < c < min_cell else c for c in counts]
    if out.count(None) == 1:
        shown = [i for i, c in enumerate(out) if c]
        if shown:
            out[min(shown, key=lambda i: counts[i])] = None
    return out


def _both(pair: Text, *figures: Any) -> Text:
    return {lang: sentence.format(*figures) for lang, sentence in pair.items()}


def _retained(run_dir: Path) -> bool:
    path = run_dir / "findings.json"
    if not path.exists():
        return False
    findings = json.loads(path.read_text(encoding="utf-8"))["findings"]
    return any(f.get("kind") == "segment_structure" and f.get("status") in {"candidate", "validated"}
               for f in findings)


def _calendar(pack: Pack, study: pd.DataFrame, pool: pd.DataFrame | None, post: str | None
              ) -> list[dict[str, Any]]:
    """By entry cohort: units of each group, those whose outcome is recorded, and whether the
    observation window is over."""
    if pack.cohort is None:
        return []
    variable = pack.cohort.variable
    cohorts = sorted(int(c) for c in study[variable].dropna().unique())
    complete = [c for c in cohorts if c not in pack.cohort.partial]
    last = max(complete) if complete else None
    term = pack.cohort.term_years
    entry = pack.counterfactual.comparison.entry if pack.counterfactual.comparison else variable

    def counts(frame: pd.DataFrame | None, column: str, observed: bool) -> list[int | None]:
        if frame is None or column not in frame or (observed and (post is None or post not in frame)):
            return [None] * len(cohorts)
        rows = frame[frame[str(post)].notna()] if observed else frame
        tally = rows[column].value_counts()
        return mask([int(tally.get(c, 0)) for c in cohorts], pack.privacy.min_cell)

    columns = {"participants": counts(study, variable, False), "comparison": counts(pool, entry, False),
               "outcome_observed_participants": counts(study, variable, True),
               "outcome_observed_comparison": counts(pool, entry, True)}
    rows = []
    for i, cohort in enumerate(cohorts):
        too_late = last is None or (term is not None and cohort + term > last)
        still_open = cohort in pack.cohort.partial or too_late
        rows.append({"cohort": cohort, "window": "open" if still_open else "complete",
                     **{name: values[i] for name, values in columns.items()}})
    return rows


def _support(pack: Pack, study: pd.DataFrame, pool: pd.DataFrame, post: str) -> tuple[int, float]:
    """Participants with a recorded outcome who share a cell of characteristics with the pool."""
    spec = pack.counterfactual
    t, c = study[study[post].notna()], pool[pool[post].notna()]
    exact = list(spec.matching.exact)
    entry_t = pack.cohort.variable if pack.cohort else None
    entry_c = spec.comparison.entry if spec.comparison else None
    if spec.matching.within_entry_period and entry_t and entry_c and entry_t in t and entry_c in c:
        t = t.assign(_entry=t[entry_t].astype("Int64").astype(str))
        c = c.assign(_entry=c[entry_c].astype("Int64").astype(str))
        exact = ["_entry", *exact]
    cell_t, cell_c = cells.cells(t, c, exact, dict(spec.matching.binned))
    inside = int(cell_t.isin(cells.supported_cells(cell_t, cell_c, pack.privacy.min_cell)).sum())
    return inside, round(100 * inside / len(t), 1)


def assess(pack: Pack, run_dir: Path, data_dir: Path | None = None) -> dict[str, Any] | None:
    """The six conditions, or None for a study without a prepared unit registry."""
    path = run_dir / "store" / "study_table.csv"
    if not pack.has_registry or not path.exists():
        return None
    study = pd.read_csv(path)
    spec, min_cell = pack.counterfactual, pack.privacy.min_cell
    outcome = spec.outcomes[0] if spec.outcomes else None
    pool, why = read_comparison(pack, data_dir.resolve() if data_dir else None)
    conditions: list[dict[str, Any]] = []

    def condition(name: str, status: str, detail: Text) -> None:
        conditions.append({"id": name, "label": CONDITIONS[name], "status": status, "detail": detail})

    strata: list[dict[str, Any]] = []
    segments = run_dir / "store" / "segments.csv"
    if _retained(run_dir) and segments.exists():
        sizes = pd.read_csv(segments)["segment"].value_counts().sort_index()
        strata = [{"segment": str(s), "participants": n}
                  for s, n in zip(sizes.index, mask([int(v) for v in sizes], min_cell), strict=True)]
        condition("stratification", "met", _both({"en": "{} segments", "fr": "{} segments"}, len(strata)))
    else:
        condition("stratification", "not_met", REASONS["no_segmentation"])
    if pack.cohort is not None:
        condition("calendar", "met", _both({"en": "{} cohorts", "fr": "{} cohortes"},
                                           int(study[pack.cohort.variable].nunique())))
    else:
        condition("calendar", "not_met", REASONS["no_cohort"])
    if pool is None or len(pool) < MIN_ARM:
        condition("comparison", "not_met", REASONS[why] if pool is None else REASONS["too_few"])
        pool = None
    else:
        condition("comparison", "met", _both({"en": "{} units", "fr": "{} unités"}, len(pool)))

    observed = False
    for name, column in (("outcome", outcome.post if outcome else None),
                         ("baseline", outcome.pre if outcome else None)):
        if column is None or pool is None:
            condition(name, "not_met", REASONS["not_declared" if column is None else "needs_comparison"])
            continue
        n_t = int(study[column].notna().sum()) if column in study else 0
        n_c = int(pool[column].notna().sum()) if column in pool else 0
        enough = min(n_t, n_c) >= MIN_ARM
        observed |= enough and name == "outcome"
        condition(name, "met" if enough else "not_met", _both(
            {"en": "{} participants, {} comparison units", "fr": "{} participants, {} unités de comparaison"},
            n_t, n_c) if enough else REASONS["too_few"])
    if pool is None or outcome is None or not observed:
        condition("support", "not_met", REASONS["needs_comparison" if pool is None else "too_few"])
    else:
        inside, share = _support(pack, study, pool, outcome.post)
        condition("support", "met" if share >= 80 else "partial" if inside >= MIN_ARM else "not_met", _both(
            {"en": "{} % of the participants with an observed outcome",
             "fr": "{} % des participants dont le résultat est observé"}, share))
    return {"conditions": conditions, "strata": strata, "pool_units": len(pool) if pool is not None else 0,
            "pool": spec.comparison.label if spec.comparison else None,
            "calendar": _calendar(pack, study, pool, outcome.post if outcome else None)}
