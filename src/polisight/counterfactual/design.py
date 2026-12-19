"""Readiness for an impact evaluation, and estimates when their conditions are met.

`assess` returns one document of aggregates:

- what a counterfactual design needs and what the study has (stratification by segment,
  calendar of cohorts, comparison pool, outcome after entry, outcome before entry, overlap);
- only when a comparison pool and an outcome observed after entry exist: a matched estimate
  and, with an outcome before entry, a difference in differences, each with its assumptions.

The comparison pool is read in memory through the same whitelist as any source and is never
written. Counts under the minimum cell are withheld.
"""

from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path
from typing import Any

import pandas as pd

from polisight.core.journal import Journal
from polisight.core.pack import OutcomeSpec, Pack
from polisight.counterfactual import estimate as est
from polisight.counterfactual import texts
from polisight.prep.ingest import SourceError, Workbooks, read_source
from polisight.prep.ops import Context, apply_operations, validate_operations

DIRECTORY = "counterfactual"
KIND = "counterfactual_design"
ID = "study_id"
MIN_ARM = 30  # fewer units than this in a group: no estimate


class CounterfactualError(RuntimeError):
    """The run cannot be read."""


def _mask(counts: list[int], min_cell: int) -> list[int | None]:
    """Withhold counts under the minimum cell (zeros are kept), and a second one when a single
    withheld count could be found by subtraction from a total."""
    small = [0 < c < min_cell for c in counts]
    if sum(small) == 1:
        rest = sorted((c, i) for i, c in enumerate(counts) if not small[i] and c > 0)
        if rest:
            small[rest[0][1]] = True
    return [None if s else c for c, s in zip(counts, small, strict=True)]


def _both(pair: dict[str, str], *figures: Any) -> dict[str, str]:
    return {lang: text.format(*figures) for lang, text in pair.items()}


def _read_comparison(pack: Pack, data_dir: Path | None) -> tuple[pd.DataFrame | None, str]:
    spec = pack.counterfactual.comparison
    if spec is None:
        return None, "not_declared"
    if data_dir is None:
        return None, "no_data_dir"
    validate_operations(spec.source.transforms)
    ctx = Context(pack=pack, journal=Journal(), mode="product", source="comparison")
    books = Workbooks()
    try:
        table = read_source(spec.source, data_dir, books, ctx)
    except SourceError:
        return None, "file_missing"
    finally:
        books.close()
    return apply_operations(table, spec.source.transforms, ctx).reset_index(drop=True), ""


def _participants(run_dir: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    registry_path = run_dir / "registry.json"
    study_path = run_dir / "store" / "study_table.csv"
    if not registry_path.exists() or not study_path.exists():
        raise CounterfactualError("not a prepared PoliSight run directory")
    study = pd.read_csv(study_path).set_index(ID)
    segments_path = run_dir / "store" / "segments.csv"
    if segments_path.exists():
        study = study.join(pd.read_csv(segments_path).set_index(ID)["segment"])
    return study, json.loads(registry_path.read_text(encoding="utf-8"))


def _structure_retained(run_dir: Path) -> bool:
    path = run_dir / "findings.json"
    if not path.exists():
        return False
    findings = json.loads(path.read_text(encoding="utf-8"))["findings"]
    return any(
        f.get("kind") == "segment_structure" and f.get("status") in {"candidate", "validated"}
        for f in findings
    )


def _calendar(
    pack: Pack, study: pd.DataFrame, pool: pd.DataFrame | None, outcome: OutcomeSpec | None, min_cell: int
) -> list[dict[str, Any]]:
    if pack.cohort is None:
        return []
    variable = pack.cohort.variable
    cohorts = sorted(int(c) for c in study[variable].dropna().unique())
    complete = [c for c in cohorts if c not in pack.cohort.partial]
    last = max(complete) if complete else None
    term = pack.cohort.term_years

    def counts(frame: pd.DataFrame | None, column: str, observed: str | None) -> list[int | None]:
        if frame is None or column not in frame.columns or (observed and observed not in frame.columns):
            return [None] * len(cohorts)
        rows = frame if observed is None else frame[frame[observed].notna()]
        tally = rows[column].value_counts()
        return _mask([int(tally.get(c, 0)) for c in cohorts], min_cell)

    entry = pack.counterfactual.comparison.entry if pack.counterfactual.comparison else variable
    post = outcome.post if outcome else None
    columns = {
        "participants": counts(study, variable, None),
        "comparison": counts(pool, entry, None),
        "outcome_observed_participants": counts(study, variable, post) if post else [None] * len(cohorts),
        "outcome_observed_comparison": counts(pool, entry, post) if post else [None] * len(cohorts),
    }
    rows = []
    for i, cohort in enumerate(cohorts):
        window = (
            "open"
            if (cohort in pack.cohort.partial or last is None or (term is not None and cohort + term > last))
            else "complete"
        )
        rows.append({"cohort": cohort, "window": window, **{k: v[i] for k, v in columns.items()}})
    return rows


def _balance(
    pack: Pack,
    t: pd.DataFrame,
    c: pd.DataFrame,
    weights: pd.Series | None,
    inside: pd.Series | None,
    pre: str | None,
) -> list[dict[str, Any]]:
    rows = []
    names = [(name, False) for name in pack.counterfactual.covariates] + ([(pre, True)] if pre else [])
    for name, baseline in names:
        if name not in t.columns or name not in c.columns:
            continue
        numeric = pd.api.types.is_numeric_dtype(t[name]) and pd.api.types.is_numeric_dtype(c[name])
        if numeric:
            pairs = [(t[name], c[name])]
        else:
            levels = sorted(set(t[name].dropna().astype(str)) | set(c[name].dropna().astype(str)))
            pairs = [
                ((t[name].astype(str) == level).astype(float), (c[name].astype(str) == level).astype(float))
                for level in levels
            ]
        before = [est.standardised_difference(x_t, x_c) for x_t, x_c in pairs]
        after = (
            [est.standardised_difference(x_t[inside], x_c, weights) for x_t, x_c in pairs]
            if weights is not None and inside is not None
            else []
        )

        def worst(values: list[float | None]) -> float | None:
            known = [v for v in values if v is not None]
            return max(known, key=abs) if known else None

        rows.append(
            {
                "variable": name,
                "baseline_outcome": baseline,
                "kind": "numeric" if numeric else "categorical, largest level",
                "before": worst(before),
                "after": worst(after) if after else None,
            }
        )
    return rows


def _estimates(
    pack: Pack, outcome: OutcomeSpec, t: pd.DataFrame, c: pd.DataFrame, min_cell: int, retained: bool
) -> dict[str, Any]:
    """Estimates for one outcome, on the units of both groups whose outcome is observed."""
    spec = pack.counterfactual.matching
    t, c = t[t[outcome.post].notna()], c[c[outcome.post].notna()]
    result: dict[str, Any] = {
        "outcome": outcome.id,
        "label": outcome.label,
        "estimates": [],
        "by_segment": [],
        "balance": [],
        "support": None,
        "means": {},
    }
    if len(t) < MIN_ARM or len(c) < MIN_ARM:
        return result
    exact, binned = list(spec.exact), dict(spec.binned)
    entry_t = pack.cohort.variable if pack.cohort else None
    entry_c = pack.counterfactual.comparison.entry if pack.counterfactual.comparison else None
    if spec.within_entry_period and entry_t and entry_c and entry_t in t.columns and entry_c in c.columns:
        t = t.assign(_entry=t[entry_t].astype("Int64").astype(str))
        c = c.assign(_entry=c[entry_c].astype("Int64").astype(str))
        exact = ["_entry", *exact]
    cell_t, cell_c = est.cells(t, c, exact, binned)
    kept = est.supported_cells(cell_t, cell_c, min_cell)
    inside = cell_t.isin(kept)
    weights = est.comparison_weights(cell_t, cell_c, kept) if kept else None
    n_inside = int(inside.sum())
    result["support"] = {
        "participants_with_outcome": len(t),
        "participants_matched": n_inside,
        "share_matched_pct": round(100 * n_inside / len(t), 1),
        "comparison_with_outcome": len(c),
        "comparison_used": int(cell_c.isin(kept).sum()),
        "cells": len(kept),
    }
    has_pre = bool(outcome.pre) and outcome.pre in t.columns and outcome.pre in c.columns
    both_t = t[outcome.pre].notna() if has_pre else None
    both_c = c[outcome.pre].notna() if has_pre else None
    result["means"] = {
        "participants_after": round(float(t[outcome.post].mean()), 2),
        "comparison_after": round(float(c[outcome.post].mean()), 2),
    }
    if has_pre and both_t is not None and both_c is not None:
        result["means"] |= {
            "participants_before": round(float(t.loc[both_t, outcome.pre].mean()), 2),
            "comparison_before": round(float(c.loc[both_c, outcome.pre].mean()), 2),
        }
    result["balance"] = _balance(
        pack, t, c, weights, inside if kept else None, outcome.pre if has_pre else None
    )

    produced = [est.difference("raw_difference", t[outcome.post], c[outcome.post])]
    change_t = change_c = None
    if has_pre:
        change_t, change_c = t[outcome.post] - t[outcome.pre], c[outcome.post] - c[outcome.pre]
        produced.append(est.difference("did", change_t, change_c))
    if n_inside >= MIN_ARM:
        produced.insert(1, est.matched("matched", t[outcome.post], c[outcome.post], cell_t, cell_c, kept))
        if change_t is not None and change_c is not None:
            produced.append(est.matched("matched_did", change_t, change_c, cell_t, cell_c, kept))
    for item in produced:
        if item.value is not None and min(item.n_participants, item.n_comparison) >= MIN_ARM:
            result["estimates"].append({**item.as_dict(), "assumptions": texts.REQUIRES[item.id]})

    if retained and "segment" in t.columns and n_inside >= MIN_ARM:
        design = "matched_did" if change_t is not None else "matched"
        y_t, y_c = (
            (change_t, change_c)
            if change_t is not None and change_c is not None
            else (t[outcome.post], c[outcome.post])
        )
        for segment in sorted(t["segment"].dropna().unique()):
            item = est.matched(design, y_t, y_c, cell_t, cell_c, kept, group=t["segment"] == segment)
            row: dict[str, Any] = {"segment": str(segment), "design": design}
            if item.value is None or item.n_participants < max(spec.min_group, min_cell):
                row |= {
                    "estimate": None,
                    "se": None,
                    "ci_low": None,
                    "ci_high": None,
                    "n_participants": None,
                    "note": "too few matched participants",
                }
            else:
                row |= {k: v for k, v in item.as_dict().items() if k not in {"id", "n_comparison"}}
            result["by_segment"].append(row)
    return result


def assess(run_dir: Path, pack: Pack, data_dir: Path | None = None) -> dict[str, Any]:
    """Readiness and, when their conditions are met, estimates. Aggregates only."""
    run_dir = run_dir.resolve()
    study, registry = _participants(run_dir)
    min_cell = pack.privacy.min_cell
    spec = pack.counterfactual
    pool, pool_reason = _read_comparison(pack, data_dir.resolve() if data_dir else None)
    retained = _structure_retained(run_dir) and "segment" in study.columns
    outcome = spec.outcomes[0] if spec.outcomes else None

    conditions: list[dict[str, Any]] = []

    def condition(id: str, status: str, detail: dict[str, str]) -> None:
        conditions.append({"id": id, "label": texts.CONDITIONS[id], "status": status, "detail": detail})

    strata: list[dict[str, Any]] = []
    if retained:
        sizes = study["segment"].value_counts().sort_index()
        masked = _mask([int(v) for v in sizes], min_cell)
        strata = [{"segment": str(s), "participants": n} for s, n in zip(sizes.index, masked, strict=True)]
        condition("stratification", "met", _both({"en": "{} segments", "fr": "{} segments"}, len(strata)))
    else:
        condition("stratification", "not_met", texts.REASONS["no_segmentation"])
    if pack.cohort is not None:
        n_cohorts = int(study[pack.cohort.variable].nunique())
        condition("calendar", "met", _both({"en": "{} cohorts", "fr": "{} cohortes"}, n_cohorts))
    else:
        condition("calendar", "not_met", texts.REASONS["no_cohort"])

    if pool is None:
        condition("comparison", "not_met", texts.REASONS[pool_reason])
    elif len(pool) < MIN_ARM:
        condition("comparison", "not_met", texts.REASONS["too_few"])
        pool = None
    else:
        condition("comparison", "met", _both({"en": "{} units", "fr": "{} unités"}, len(pool)))

    def observed(column: str | None) -> tuple[int, int]:
        if column is None or pool is None or column not in study.columns or column not in pool.columns:
            return 0, 0
        return int(study[column].notna().sum()), int(pool[column].notna().sum())

    counts_text = {
        "en": "{} participants, {} comparison units",
        "fr": "{} participants, {} unités de comparaison",
    }
    states = {}
    for id, column in (
        ("outcome", outcome.post if outcome else None),
        ("baseline", outcome.pre if outcome else None),
    ):
        n_t, n_c = observed(column)
        if column is None:
            states[id] = "not_met"
            condition(id, "not_met", texts.REASONS["not_declared"])
        elif pool is None:
            states[id] = "not_met"
            condition(id, "not_met", texts.REASONS["needs_comparison"])
        elif min(n_t, n_c) < MIN_ARM:
            states[id] = "not_met"
            condition(id, "not_met", texts.REASONS["too_few"])
        else:
            states[id] = "met"
            condition(id, "met", _both(counts_text, n_t, n_c))

    outcomes: list[dict[str, Any]] = []
    if pool is not None and states["outcome"] == "met":
        outcomes = [
            _estimates(pack, o, study, pool, min_cell, retained)
            for o in spec.outcomes
            if o.post in study.columns and o.post in pool.columns
        ]
    support = outcomes[0]["support"] if outcomes else None
    if support is None:
        condition("support", "not_met", texts.REASONS["needs_comparison" if pool is None else "too_few"])
    else:
        share = support["share_matched_pct"]
        condition(
            "support",
            "met" if share >= 80 else "partial" if support["participants_matched"] >= MIN_ARM else "not_met",
            _both(
                {
                    "en": "{} % of the participants with an observed outcome",
                    "fr": "{} % des participants dont le résultat est observé",
                },
                share,
            ),
        )

    used = sorted(
        {a for o in outcomes for e in o["estimates"] for a in e["assumptions"]}
        | ({"segments_descriptive"} if any(o["by_segment"] for o in outcomes) else set())
    )
    return {
        "kind": KIND,
        "label": texts.LABEL,
        "separate_from_findings": True,
        "run_id": registry["run_id"],
        "pack": {"id": pack.id, "version": pack.version},
        "min_cell": min_cell,
        "comparison_pool": spec.comparison.label if spec.comparison else None,
        "matching": {
            "exact": spec.matching.exact,
            "binned": spec.matching.binned,
            "within_entry_period": spec.matching.within_entry_period,
            "covariates": spec.covariates,
        },
        "conditions": conditions,
        "estimates_produced": any(o["estimates"] for o in outcomes),
        "stratification": strata,
        "calendar": _calendar(pack, study, pool, outcome, min_cell),
        "outcomes": outcomes,
        "assumptions": {name: texts.ASSUMPTIONS[name] for name in used},
        "estimators": texts.ESTIMATORS,
    }


# ---- the note (one self-contained page per language) --------------------------------------


def _cell(value: Any, lang: str) -> str:
    if value is None:
        return f"<td class='w'>{texts.NOTE['withheld'][lang]}</td>"
    if isinstance(value, float):
        text = f"{value:+.2f}" if abs(value) < 100 else f"{value:.0f}"
        return f"<td class='n'>{text.replace('.', ',') if lang == 'fr' else text}</td>"
    return f"<td>{html.escape(str(value))}</td>"


def _table(head: list[str], rows: list[list[Any]], lang: str) -> str:
    if not rows:
        return ""
    body = "".join("<tr>" + "".join(_cell(v, lang) for v in row) + "</tr>" for row in rows)
    return (
        "<table><thead><tr>"
        + "".join(f"<th>{html.escape(h)}</th>" for h in head)
        + f"</tr></thead><tbody>{body}</tbody></table>"
    )


STYLE = (
    "body{font:16px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;"
    "color:#1b1f24;background:#fff}h1{font-size:1.5rem}h2{font-size:1.15rem;margin-top:2rem}"
    ".label{border:2px solid #8a4b00;background:#fff6e5;padding:.8rem 1rem;border-radius:.4rem}"
    "table{border-collapse:collapse;margin:.6rem 0;width:100%}th,td{border-bottom:1px solid #d0d7de;"
    "padding:.3rem .5rem;text-align:start;vertical-align:top}td.n{text-align:end;"
    "font-variant-numeric:tabular-nums}td.w{color:#6e7781;font-style:italic}"
    ".note{color:#424a53}"
)


def render_note(design: dict[str, Any], lang: str) -> str:
    """The design as one page, in one language. No script, no address of another host."""
    t = {key: value[lang] for key, value in texts.NOTE.items()}
    out = [
        f"<!doctype html><html lang='{lang}'><head><meta charset='utf-8'>",
        f"<title>{html.escape(t['title'])}</title><style>{STYLE}</style></head><body>",
        f"<h1>{html.escape(t['title'])}</h1>",
        f"<p class='label'>{html.escape(design['label'][lang])}</p>",
        f"<h2>{html.escape(t['h_ready'])}</h2>",
        _table(
            [t["condition"], t["status"], t["detail"]],
            [
                [c["label"][lang], texts.STATUS[c["status"]][lang], c["detail"][lang]]
                for c in design["conditions"]
            ],
            lang,
        ),
    ]
    if design["comparison_pool"]:
        out.append(
            f"<p class='note'>{html.escape(t['pool'])}: {html.escape(design['comparison_pool'][lang])}.</p>"
        )
    if design["stratification"]:
        out += [
            f"<h2>{html.escape(t['h_strata'])}</h2>",
            _table(
                [t["segment"], t["units"]],
                [[s["segment"], s["participants"]] for s in design["stratification"]],
                lang,
            ),
        ]
    if design["calendar"]:
        out += [
            f"<h2>{html.escape(t['h_calendar'])}</h2>",
            _table(
                [t["cohort"], t["units"], t["comparison"], t["observed_p"], t["observed_c"], t["window"]],
                [
                    [
                        r["cohort"],
                        r["participants"],
                        r["comparison"],
                        r["outcome_observed_participants"],
                        r["outcome_observed_comparison"],
                        t[r["window"]],
                    ]
                    for r in design["calendar"]
                ],
                lang,
            ),
        ]
    if not design["estimates_produced"]:
        out.append(f"<h2>{html.escape(t['h_estimates'])}</h2><p>{html.escape(t['no_estimate'])}</p>")
    for outcome in design["outcomes"]:
        if not outcome["estimates"]:
            continue
        name = outcome["label"].get(lang) or outcome["outcome"]
        out += [
            f"<h2>{html.escape(t['h_balance'])}</h2><p class='note'>{html.escape(t['balance_note'])}</p>",
            _table(
                [t["variable"], t["before"], t["after"]],
                [
                    [t["baseline_row"] if b["baseline_outcome"] else b["variable"], b["before"], b["after"]]
                    for b in outcome["balance"]
                ],
                lang,
            ),
            f"<h2>{html.escape(t['h_estimates'])}</h2>",
            f"<p>{html.escape(t['outcome'])}: {html.escape(name)}.</p>",
            f"<p class='note'>{html.escape(t['estimate_note'])}</p>",
            _table(
                [t["estimator"], t["estimate"], t["interval"], t["units"], t["comparison"], t["needs"]],
                [
                    [
                        design["estimators"][e["id"]][lang],
                        e["estimate"],
                        f"[{e['ci_low']:+.2f} ; {e['ci_high']:+.2f}]",
                        e["n_participants"],
                        e["n_comparison"],
                        ", ".join(
                            str(n)
                            for n in sorted(
                                sorted(design["assumptions"]).index(a) + 1 for a in e["assumptions"]
                            )
                        ),
                    ]
                    for e in outcome["estimates"]
                ],
                lang,
            ),
        ]
        if outcome["by_segment"]:
            out += [
                f"<h2>{html.escape(t['h_segments'])}</h2>",
                _table(
                    [t["segment"], t["estimate"], t["interval"], t["units"]],
                    [
                        [
                            s["segment"],
                            s["estimate"],
                            None if s["estimate"] is None else f"[{s['ci_low']:+.2f} ; {s['ci_high']:+.2f}]",
                            s["n_participants"],
                        ]
                        for s in outcome["by_segment"]
                    ],
                    lang,
                ),
            ]
    if design["assumptions"]:
        items = "".join(
            f"<li>{html.escape(design['assumptions'][a][lang])}</li>" for a in sorted(design["assumptions"])
        )
        out.append(f"<h2>{html.escape(t['h_assumptions'])}</h2><ol>{items}</ol>")
    out.append("</body></html>")
    return "\n".join(out)


def write_design(
    run_dir: Path, pack: Pack, data_dir: Path | None = None, languages: tuple[str, ...] = ("en", "fr")
) -> dict[str, Any]:
    """Write `<run>/counterfactual/` (design.json, one note per language, manifest) and return the design.

    Nothing else in the run directory is touched.
    """
    design = assess(run_dir, pack, data_dir)
    out = run_dir.resolve() / DIRECTORY
    out.mkdir(exist_ok=True)
    files = {"design.json": json.dumps(design, indent=2, sort_keys=True, ensure_ascii=False) + "\n"}
    for lang in languages:
        files[f"design_note_{lang}.html"] = render_note(design, lang)
    manifest = {"kind": KIND, "run_id": design["run_id"], "separate_from_findings": True, "files": {}}
    for name, content in files.items():
        (out / name).write_text(content, encoding="utf-8")
        manifest["files"][name] = hashlib.sha256(content.encode("utf-8")).hexdigest()
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return design
