"""`qualitative.themes`: how often each code of the approved codebook was given, and how far to trust it.

No contribution is quoted, in a finding or anywhere outside zone A. Counts go through the disclosure gate
before a sentence is written with them.
"""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel

from polisight.disclosure.export import THEMES_RULE
from polisight.disclosure.gate import protect
from polisight.findings.model import Diagnostic, FilterResult, QualitativeBlock
from polisight.methods.context import MethodContext, NotReadyError
from polisight.methods.spec import DiagnosticSpec, MethodResult, MethodSpec, Requirement
from polisight.qualitative.agreement import Agreement, agreement, kappa
from polisight.qualitative.codebook import approved
from polisight.qualitative.corpus import QualitativeError, load_contributions
from polisight.qualitative.records import MIN_SAMPLE, human_coding, load_coding
from polisight.validation.filters import filters_from_diagnostics

MIN_KAPPA = 0.60
DIAGNOSTICS = (
    DiagnosticSpec(
        "agreement",
        {"en": "agreement of the model's coding with a person's (Cohen's kappa)",
         "fr": "accord du codage du modèle avec celui d'une personne (kappa de Cohen)"},
        {"min": MIN_KAPPA}, "not_credible", "statistical"),
    DiagnosticSpec(
        "agreement_by_language",
        {"en": "lowest agreement among the languages of the contributions",
         "fr": "accord le plus faible parmi les langues des contributions"},
        {"min": MIN_KAPPA}, "warning", "statistical"),
    DiagnosticSpec(
        "not_coded",
        {"en": "contributions that the model could not code, in %",
         "fr": "contributions que le modèle n'a pas pu coder, en %"},
        {"max": 5.0}, "warning", "statistical"),
    DiagnosticSpec(
        "stability",
        {"en": "agreement of the coding with a second pass, the codes listed in the opposite order",
         "fr": "accord du codage avec un second passage, les codes étant donnés dans l'ordre inverse"},
        {"min": MIN_KAPPA}, "warning", "robustness"),
)
FEEDS: dict[str, str] = {d.id: d.filter for d in DIAGNOSTICS}
LIMITS = [{
    "id": "Q1", "family": "qualitative",
    "limit": "A theme counts contributions, not people of the population: those who answer are not a sample "
             "of those concerned, and one person may have written several contributions.",
    "limit_fr": "Un thème compte des contributions, et non des personnes de la population : celles et ceux "
                "qui répondent ne sont pas un échantillon des personnes concernées, et une même personne a "
                "pu écrire plusieurs contributions.",
}]


def _diagnostic(id: str, value: float | None) -> Diagnostic:
    spec = next(d for d in DIAGNOSTICS if d.id == id)
    kind, limit = next(iter(spec.threshold.items()))
    verdict = "not_applicable" if value is None else \
        "pass" if (value >= limit if kind == "min" else value <= limit) else "fail"
    return Diagnostic(id=id, label=dict(spec.text), value=None if value is None else round(value, 3),
                      threshold=dict(spec.threshold), verdict=verdict, on_fail=spec.on_fail)


def theme_table(codes: list[str], given: dict[str, list[str]], groups: dict[str, str]) -> pd.DataFrame:
    """Contributions that raise each theme, in all and by respondent group."""
    names = sorted({groups[i] for i in given} - {""})
    rows = []
    for code in codes:
        for group in ["all", *(names if len(names) > 1 else [])]:
            ids = [i for i in given if group in ("all", groups[i])]
            raised = sum(code in given[i] for i in ids)
            rows.append({"theme": code, "respondent_group": group, "n": len(ids), "cell_n": raised,
                         "share_pct": round(100 * raised / len(ids), 1) if ids else np.nan})
    return pd.DataFrame(rows, columns=["theme", "respondent_group", "n", "cell_n", "share_pct"])


def pairs_table(codes: list[str], given: dict[str, list[str]]) -> pd.DataFrame:
    """Contributions that raise two themes together."""
    count = {code: sum(code in v for v in given.values()) for code in codes}
    rows = [{"first": a, "second": b, "n_first": count[a], "n_second": count[b],
             "cell_n": sum(a in v and b in v for v in given.values())}
            for a, b in itertools.combinations(codes, 2)]
    return pd.DataFrame([r for r in rows if r["cell_n"]],
                        columns=["first", "second", "n_first", "n_second", "cell_n"])


class Themes:
    spec = MethodSpec(
        id="qualitative.themes",
        version="1",
        family="qualitative",
        title={"en": "Themes in qualitative material", "fr": "Thèmes du matériau qualitatif"},
        answers=frozenset({"perception_and_experience", "implementation"}),
        requires=(Requirement(shape="qualitative_corpus", roles=frozenset({"contribution_id"}),
                              optional_roles=frozenset({"respondent_group", "text", "language"})),),
        finding_kinds=frozenset({"qualitative_theme"}),
        needs_locked_plan=False,
        diagnostics=DIAGNOSTICS,
        limits=("Q1",),
    )

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        try:
            record, first, second = load_coding(ctx.run_dir)
        except QualitativeError as exc:
            raise NotReadyError(str(exc)) from exc
        found = approved(ctx.run_dir)
        assert found is not None
        codebook, approval = found
        person = human_coding(ctx.run_dir)
        measured = {a.code: a for a in agreement(ctx.run_dir, ctx.min_cell)}
        codes = [c.id for c in codebook.codes]
        given = {i: v for i, v in first.items() if v is not None}
        groups = {c.id: c.group for c in load_contributions(ctx.run_dir)}
        table = theme_table(codes, given, groups)
        table.to_csv(ctx.directory / "themes.csv", index=False)
        pairs_table(codes, given).to_csv(ctx.directory / "cooccurrence.csv", index=False)
        safe, _ = protect(table, THEMES_RULE, ctx.min_cell)
        questions = [q.id for q in ctx.pack.evaluation.questions if q.type in self.spec.answers
                     and q.type == "perception_and_experience"]
        uncoded = 100 * record["not_coded"] / record["contributions"]
        rare = 0
        for code in codebook.codes:
            rows = safe[safe["theme"] == code.id].set_index("respondent_group")
            raised = int(table.loc[(table["theme"] == code.id) & (table["respondent_group"] == "all"),
                                   "cell_n"].iloc[0])
            if raised < ctx.min_cell:
                rare += 1  # counted, not named: the exported table shows the cell as withheld
                continue
            agreed = measured[code.id]
            twice = [i for i, v in second.items() if v is not None and i in given]
            checks = [
                _diagnostic("agreement", agreed.kappa),
                _diagnostic("agreement_by_language", min(
                    (v for _, v in agreed.by_language.values() if v is not None), default=None)),
                _diagnostic("not_coded", uncoded),
                _diagnostic("stability", kappa([code.id in given[i] for i in twice],
                                               [code.id in (second[i] or []) for i in twice])),
            ]
            filters = filters_from_diagnostics(
                checks, FEEDS, interpretability_evidence=["the code is defined in a codebook that a person "
                                                          "approved"])
            if not agreed.assessed:
                # Neither credible nor not credible: it stays a candidate until a person codes a sample.
                filters.statistical = FilterResult(status="pending", evidence=[
                    _not_assessed(agreed, ctx.min_cell), *filters.statistical.evidence])
            stats = ctx.findings.stats()
            for group, row in rows.iterrows():
                label = "" if group == "all" else str(group)
                if pd.isna(row["share_pct"]):
                    stats.withhold("share of contributions", unit="%", group=label)
                else:
                    stats.add("share of contributions", float(row["share_pct"]), unit="%", group=label,
                              numerator_n=int(row["cell_n"]), denominator_n=int(row["n"]), digits=1)
            if agreed.kappa is not None:
                stats.add("agreement with a person (kappa)", agreed.kappa, denominator_n=agreed.n, digits=2)
            en, fr = (_statement(code.label.get(lang) or code.label["en"], rows.loc["all"], agreed, lang)
                      for lang in ("en", "fr"))
            ctx.findings.add(
                "qualitative_theme", en, fr, stats, filters, questions=questions,
                subject={"theme": code.id},
                qualitative=QualitativeBlock(
                    code=code.id, label=code.label, definition=code.definition,
                    codebook={"hash": codebook.hash, "approved_by": approval["approved_by"],
                              "at": approval["at"], "codes": len(codes)},
                    coding={k: record[k] for k in ("model", "seed", "prompt", "contributions", "coded",
                                                   "not_coded")},
                    agreement={
                        "contributions": agreed.n, "kappa": _round(agreed.kappa),
                        "coded_by": person["coded_by"] if person else "",
                        "by_language": {lang: {"contributions": n, "kappa": _round(k)}
                                        for lang, (n, k) in agreed.by_language.items() if n >= ctx.min_cell}},
                    diagnostics=checks),
                limits=["Q1"])
        ctx.journal.log("themes", "qualitative", "count", "contributions counted by code",
                        counts={"contributions": len(groups), "coded": len(given), "codes": len(codes),
                                "codes_under_minimum_cell": rare})
        return MethodResult(findings=ctx.findings.findings, limits=LIMITS)


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 2)


def _not_assessed(agreed: Agreement, min_cell: int) -> str:
    if agreed.n < MIN_SAMPLE:
        return f"agreement not assessed: a person coded {agreed.n} contributions, {MIN_SAMPLE} are needed"
    return f"agreement not assessed: the code is too rare in the sample (under {min_cell} contributions)"


def _statement(label: str, row: Any, agreed: Agreement, lang: str) -> str:
    known = not pd.isna(row["share_pct"])
    if lang == "en":
        first = f"“{label}” is raised in " + (
            f"{int(row['cell_n'])} of {int(row['n'])} contributions coded ({float(row['share_pct']):.1f} %)."
            if known else "contributions whose number is withheld (minimum cell).")
        second = (f" Agreement of the model's coding with a person's: kappa {agreed.kappa:.2f}, on "
                  f"{agreed.n} contributions." if agreed.kappa is not None
                  else " Agreement of the model's coding with a person's is not assessed.")
        return first + second
    first = f"« {label} » est évoqué dans " + (
        f"{int(row['cell_n'])} contributions codées sur {int(row['n'])} "
        f"({float(row['share_pct']):.1f} %).".replace(".", ",", 1)
        if known else "des contributions dont le nombre n'est pas divulgué (cellule minimale).")
    second = (f" Accord du codage du modèle avec celui d'une personne : kappa de {agreed.kappa:.2f}".replace(
              ".", ",") + f", sur {agreed.n} contributions."
              if agreed.kappa is not None
              else " L'accord du codage du modèle avec celui d'une personne n'est pas évalué.")
    return first + second
