"""Build a report from the exported tables and findings (docs/SPEC.md, LL-6).

Everything comes from zone C: tables that passed the disclosure gate and findings whose
sentences were written by templates. No language model is involved, so the report is
available when no model server is.
"""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from polisight.core.french import words_of_others
from polisight.core.pack import Pack
from polisight.disclosure.export import ExportBundle
from polisight.disclosure.gate import OTHER, WITHHELD
from polisight.reports import charts, effects
from polisight.reports.model import Bullets, Figure, Heading, Paragraph, Report, Table
from polisight.reports.questions import build_by_question
from polisight.reports.strings import REASONS_FR, text
from polisight.reports.texts import add_texts
from polisight.reports.value import add_value

FUNCTIONS = ("allocation", "steering", "vigilance", "accountability")
MISSING = "–"


def _is_missing(value: object) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value)) or value is pd.NA


def _number(value: object, kind: str) -> str:
    number = float(value)  # type: ignore[arg-type]
    if kind == "count":
        return f"{round(number):,}".replace(",", " ")
    if kind == "pct":
        return f"{number:.1f}"
    if kind == "index":
        return f"{number:.3f}"
    if number == round(number):
        return f"{round(number):,}".replace(",", " ")
    return f"{number:,.2f}".replace(",", " ")


class _Builder:
    def __init__(self, bundle: ExportBundle, pack: Pack, lang: str) -> None:
        self.bundle, self.pack, self.lang = bundle, pack, lang
        self.report = Report(title=pack.title.get(lang) or next(iter(pack.title.values())),
                             subtitle=self.t("subtitle"), lang=lang)

    def t(self, key: str, **values: object) -> str:
        return text(key, self.lang, **values)

    # ------------------------------------------------------------------ cells
    def cell(self, row: Any, column: str, kind: str) -> str:
        value = row[column]
        if _is_missing(value):
            hidden = column in str(row.get(WITHHELD, "") or "").split(";")
            return self.t("withheld") if hidden else MISSING
        if kind == "text":
            return self.label(value)
        if kind == "bool":
            return self.t("yes") if str(value) in {"True", "1", "true"} else self.t("no")
        if kind == "year":
            return str(round(float(value)))
        return _number(value, kind)

    def label(self, value: object) -> str:
        """Display form of a category value."""
        if value == OTHER:
            return self.t("other_category")
        if value == "all":
            return self.t("all")
        if isinstance(value, float) and value == round(value):
            return str(round(value))
        return str(value)

    def table(self, frame: pd.DataFrame | None, columns: list[tuple[str, str, str]],
              caption: str) -> None:
        """A table with one row per row of `frame`; `columns` are (column, label key, kind)."""
        if frame is None or frame.empty:
            return
        rows = [[self.cell(row, column, kind) for column, _, kind in columns]
                for row in frame.to_dict("records")]
        self.report.add(Table(
            columns=[self.t(key) for _, key, _ in columns], rows=rows, caption=caption,
            count_columns=[i for i, (_, _, kind) in enumerate(columns) if kind == "count"],
            numeric_columns=[i for i, (_, _, kind) in enumerate(columns)
                             if kind in {"count", "pct", "index", "number"}]))

    def pivot(self, frame: pd.DataFrame | None, index: list[tuple[str, str]], across: str,
              value: str, kind: str, caption: str) -> None:
        """Rows by `index`, one column per value of `across`, cells from `value`."""
        if frame is None or frame.empty:
            return
        heads = list(dict.fromkeys(frame[across]))
        keys = [column for column, _ in index]
        rows = []
        for key, part in frame.groupby(keys, sort=False, dropna=False):
            key = key if isinstance(key, tuple) else (key,)
            by_head = {record[across]: record for record in part.to_dict("records")}
            cells = [self.label(k) for k in key]
            for head in heads:
                cells.append(self.cell(by_head[head], value, kind) if head in by_head else MISSING)
            rows.append(cells)
        first = len(index)
        self.report.add(Table(
            columns=[self.t(label) for _, label in index] + [self.label(h) for h in heads],
            rows=rows, caption=caption,
            count_columns=list(range(first, first + len(heads))) if kind == "count" else [],
            numeric_columns=list(range(first, first + len(heads)))))

    # --------------------------------------------------------------- sections
    def front(self, kind: str | None = None) -> None:
        registry, findings = self.bundle.registry, self.bundle.findings
        stock = self.bundle.get("segment_stock")
        agreement = self.bundle.get("agreement_between_methods")
        units = int(pd.to_numeric(stock["stock_n"], errors="coerce").sum()) \
            if stock is not None and stock["stock_n"].notna().all() else (
                int(agreement["n"].iloc[0]) if agreement is not None else None)
        mode = self.t("mode_replication" if registry["mode"] == "replication" else "mode_product")
        rows = [[self.t("study"), f"{self.report.title} ({registry['pack']['id']})"],
                [self.t("run"), registry["run_id"]],
                [self.t("mode"), mode],
                [self.t("pack_version"), registry["pack"]["version"]],
                [self.t("code_version"), registry["code_version"]],
                [self.t("data_hash"), registry["data_hash"][:16]],
                [self.t("min_cell"), str(self.bundle.min_cell)]]
        if units is not None:
            rows.insert(3, [self.t("units"), _number(units, "count")])
        validated = sum(f["status"] == "validated" for f in findings)
        shown = sum(f["status"] in {"validated", "candidate"} for f in findings)
        status = self.t("status_none_validated") if validated == 0 else self.t(
            "status_some_validated", validated=validated, total=shown)
        if self.bundle.signoff:
            reviewed = sum(f.get("review") is not None for f in findings)
            status = self.t("status_signed_off", reviewer=self.bundle.signoff["reviewer"],
                            date=str(self.bundle.signoff["at"])[:10], validated=validated,
                            total=max(reviewed, validated))
        cells = self.t("read_cells", min_cell=self.bundle.min_cell)
        if kind is None:
            kind = effects.t("reading", self.lang) if effects.impact_findings(self.bundle) \
                else self.t("read_descriptive")
        reading = [kind, cells]
        if self.pack.has_registry:
            reading = [kind, self.t("read_segments"), self.t("read_atypical"), cells, self.t("read_text")]
        self.report.add(Paragraph(status, "lead"))
        same = self.bundle.same_person
        if same:
            whole = len(same["findings"]) == same["accepted"]
            self.report.add(Paragraph(self.t(
                "same_person_all" if whole else "same_person_some", name=", ".join(same["people"]),
                n=len(same["findings"]), total=same["accepted"], ids=", ".join(same["findings"])), "lead"))
        for other in self.bundle.elsewhere:
            self.report.add(Paragraph(self.t("elsewhere", name=other["name"], code=other["code"],
                                             n=other["results"]), "lead"))
        self.report.add(
            Heading(self.t("h_identity")),
            Table([self.t("item"), self.t("value")], rows),
            Heading(self.t("h_reading")),
            Bullets(reading))

    def findings(self) -> None:
        self.report.add(Heading(self.t("h_findings")))
        live = [f for f in self.bundle.findings if f["status"] in {"candidate", "validated"}]
        for function in FUNCTIONS:
            self.report.add(Heading(self.t(f"fn_{function}"), 3))
            items = [f"{f['id']} ({self.t('st_' + f['status'])}"
                     + (f"; {self.t('named', name=f['name'])}" if f.get("name") else "")
                     + f"). {f['statement']['text'][self.lang]}"
                     for f in live if function in f["functions"]]
            self.report.add(Bullets(items) if items else Paragraph(self.t("none")))

    def texts(self) -> None:
        """Texts of the local model that the reviewer accepted."""
        texts = [t for t in self.bundle.accepted_texts if t.get("language") == self.lang]
        if texts:
            self.report.add(Heading(self.t("h_texts")), Paragraph(self.t("texts_note")))
            for item in texts:
                claims = list(item.get("claims") or [])
                claims += [item[key] for key in ("aggregate_view", "structural_view", "question")
                           if item.get(key)]
                title = item.get("title") or item.get("name") or ""
                lines = [f"{claim['text']} [{', '.join(claim.get('cites', []))}]" for claim in claims]
                if title:
                    self.report.add(Heading(str(title), 3))
                self.report.add(Bullets(lines))

    def population(self) -> None:
        """What phase 1 says of the population reached."""
        self.findings()
        self.structure()
        self.atypical()
        self.dynamics()
        self.free_text()
        self.coverage()

    def structure(self) -> None:
        get = self.bundle.get
        self.report.add(Heading(self.t("h_structure")))
        if not self.bundle.structure_retained:
            self.report.add(Paragraph(self.t("no_structure"), "note"))
        stability = get("stability")
        if stability is not None:
            stock = get("segment_stock")
            retained = str(len(stock)) if stock is not None else None
            rows = [(f"k = {int(r['k'])}", float(r["ari_mean"])) for r in stability.to_dict("records")]
            self.report.add(Figure(
                charts.horizontal_bars(rows, label=self.t("fig_stability"),
                                       highlight=f"k = {retained}" if retained else None),
                self.t("fig_stability"), self.t("fig_stability")))
        self.table(stability, [("k", "k", "count"), ("ari_mean", "ari_mean", "index"),
                               ("ari_sd", "ari_sd", "index"),
                               ("held_out_mean", "held_out_mean", "index"),
                               ("resamples", "resamples", "count")], self.t("c_stability"))
        self.report.tables()[-1].count_columns = []  # k and resamples are settings, not units
        self.table(get("k_selection"), [("k", "k", "count"), ("inertia", "inertia", "number"),
                                        ("silhouette", "silhouette", "index"),
                                        ("davies_bouldin", "davies_bouldin", "index"),
                                        ("calinski_harabasz", "calinski_harabasz", "number")],
                   self.t("c_k_selection"))
        self.report.tables()[-1].count_columns = []
        self.table(get("agreement_between_methods"),
                   [("pair", "pair", "text"), ("ari", "ari", "index"),
                    ("matched_one_to_one", "matched", "count"), ("n", "n", "count")],
                   self.t("c_agreement"))
        self.table(get("segment_stock"), [("segment", "segment", "text"), ("stock_n", "n", "count"),
                                          ("stock_share_pct", "share_pct", "pct")],
                   self.t("c_sizes"))
        self.pivot(get("profile_medians"), [("variable", "variable")], "segment", "value",
                   "number", self.t("c_medians"))
        self.pivot(get("profile_rates"), [("variable", "variable")], "segment", "value", "pct",
                   self.t("c_rates"))
        self.pivot(get("profile_shares"), [("variable", "variable"), ("category", "category")],
                   "segment", "value", "pct", self.t("c_shares"))

    def atypical(self) -> None:
        get = self.bundle.get
        self.report.add(Heading(self.t("h_atypical")), Paragraph(self.t("atypical_note"), "note"))
        self.table(get("atypical_cases_by_segment"),
                   [("segment", "segment", "text"), ("n", "n", "count"), ("dbscan", "dbscan", "count"),
                    ("iforest", "iforest", "count"), ("lof", "lof", "count"),
                    ("concordant", "concordant", "count")], self.t("c_atypical_segment"))
        rows = []
        for name, statistic, kind, factor in (("atypical_profile_medians", "median", "number", 1.0),
                                              ("atypical_profile_rates", "rate", "pct", 100.0)):
            frame = get(name)
            if frame is None:
                continue
            for variable, part in frame.groupby("variable", sort=False):
                by_group = {r["group"]: r for r in part.to_dict("records")}
                cells = [str(variable), self.t(statistic)]
                for group in ("atypical", "rest"):
                    record = dict(by_group.get(group, {"value": None}))
                    if not _is_missing(record.get("value")):
                        record["value"] = float(record["value"]) * factor
                    cells.append(self.cell(record, "value", kind))
                rows.append(cells)
        if rows:
            self.report.add(Table([self.t("variable"), self.t("statistic"), self.t("atypical"),
                                   self.t("rest")], rows, self.t("c_atypical_profile"),
                                  numeric_columns=[2, 3]))

    def dynamics(self) -> None:
        get = self.bundle.get
        composition = get("cohort_composition")
        survival = get("survival_signal_by_cohort")
        if composition is None and survival is None:
            return
        self.report.add(Heading(self.t("h_dynamics")))
        if composition is not None:
            frame = composition.copy()
            partial = {c for c, flag in zip(frame["cohort"], frame["partial"], strict=True)
                       if str(flag) == "True"}
            frame["cohort_label"] = [
                f"{round(float(c))} ({self.t('partial_mark')})" if c in partial
                else str(round(float(c))) for c in frame["cohort"]]
            series = list(dict.fromkeys(frame["segment"]))
            if len(series) <= charts.MAX_SERIES:
                rows = []
                for cohort, part in frame.groupby("cohort_label", sort=False):
                    shares = {r["segment"]: r["share_pct"] for r in part.to_dict("records")}
                    rows.append((str(cohort), [None if _is_missing(shares.get(s)) else
                                               float(shares[s]) for s in series]))
                self.report.add(Figure(
                    charts.stacked_shares(rows, [str(s) for s in series],
                                          label=self.t("fig_cohorts"),
                                          withheld_label=self.t("withheld")),
                    self.t("fig_cohorts"), self.t("fig_cohorts")))
            sizes = frame.drop_duplicates("cohort_label")[["cohort_label", "cohort_n"]]
            self.pivot(frame, [("cohort_label", "cohort")], "segment", "share_pct", "pct",
                       self.t("c_cohorts"))
            table = self.report.tables()[-1]
            table.columns.insert(1, self.t("n"))
            for row, size in zip(table.rows, sizes["cohort_n"], strict=True):
                row.insert(1, self.t("withheld") if _is_missing(size) else _number(size, "count"))
            table.count_columns = [1]
            table.numeric_columns = list(range(1, len(table.columns)))
        if survival is not None:
            self.report.add(Paragraph(self.t("survival_note"), "note"))
            self.table(survival, [("cohort", "cohort", "year"), ("n", "n", "count"),
                                  ("signal_n", "signal_n", "count"), ("rate_pct", "rate_pct", "pct"),
                                  ("at_term", "at_term", "bool")], self.t("c_survival"))

    def free_text(self) -> None:
        get = self.bundle.get
        terms = get("topic_terms")
        if terms is None and get("topics_by_cohort") is None:
            return
        self.report.add(Heading(self.t("h_text")))
        if terms is not None:
            rows = [[f"T{int(topic)}", ", ".join(part.sort_values("rank")["term"].astype(str))]
                    for topic, part in terms.groupby("topic", sort=True)]
            self.report.add(Table([self.t("topic"), self.t("terms")], rows, self.t("c_topics")))
        trends = get("topic_trends")
        if trends is not None:
            frame = trends.assign(topic=[f"T{int(t)}" for t in trends["topic"]],
                                  direction=[self.t(str(d)) for d in trends["direction"]])
            self.table(frame, [("topic", "topic", "text"), ("direction", "direction", "text"),
                               ("rank_correlation", "rank_correlation", "index"),
                               ("steady", "steady", "bool")], self.t("c_topic_trends"))
        nomenclature = get("topics_and_official_categories")
        if nomenclature is not None:
            frame = nomenclature.assign(topic=[f"T{int(t)}" for t in nomenclature["topic"]])
            self.table(frame, [("topic", "topic", "text"), ("n", "documents", "count"),
                               ("top_category", "top_category", "text"),
                               ("top_category_share_pct", "top_category_share", "pct"),
                               ("categories", "categories", "number")], self.t("c_nomenclature"))
        by_cohort = get("topics_by_cohort")
        if by_cohort is not None:
            frame = by_cohort.assign(topic=[f"T{int(t)}" for t in by_cohort["topic"]],
                                     cohort=[str(round(float(c))) for c in by_cohort["cohort"]])
            self.pivot(frame, [("cohort", "cohort")], "topic", "share_pct", "pct",
                       self.t("c_topics_cohort"))

    def coverage(self) -> None:
        names = [n for n in self.bundle.tables if n.startswith("selection_contrast_")]
        enrichment = self.bundle.get("enrichment_medians")
        if not names and enrichment is None:
            return
        self.report.add(Heading(self.t("h_coverage")), Paragraph(self.t("coverage_note"), "note"))
        for name in names:
            self.table(self.bundle.get(name),
                       [("segment", "segment", "text"), ("n", "n", "count"),
                        ("inside_n", "inside_n", "count"), ("coverage_pct", "coverage_pct", "pct"),
                        ("share_of_subpopulation_pct", "share_sub", "pct"),
                        ("share_of_population_pct", "share_pop", "pct")],
                       self.t("c_contrast", name=name.removeprefix("selection_contrast_")))
        if enrichment is not None:
            groups = enrichment.drop_duplicates(["link", "group"]).assign(
                group=lambda f: [self.t(f"{g}_group") if g in {"matched", "unmatched"} else g
                                 for g in f["group"]])
            self.table(groups, [("link", "link", "text"), ("group", "group", "text"),
                                ("n", "n", "count")], self.t("c_enrichment"))

    def limits(self) -> None:
        self.report.add(Heading(self.t("h_limits")))
        key = "limit_fr" if self.lang == "fr" else "limit"
        rows = [[item["id"], self.t(f"fam_{item['family']}"), item.get(key) or item["limit"]]
                for item in self.bundle.limits]
        self.report.add(Table(["Id", self.t("family"), self.t("limit")], rows))
        self.report.add(Heading(self.t("h_rejected")), Paragraph(self.t("rejected_intro")))
        rows = []
        for finding in self.bundle.findings:
            if finding["status"] in {"rejected", "artefact"}:
                reason = finding.get("reason", "")
                if self.lang == "fr":
                    reason = REASONS_FR.get(reason, reason)
                rows.append([finding["id"], self.t("st_" + finding["status"]),
                             finding["statement"]["text"][self.lang], reason])
        if rows:
            self.report.add(Table(["Id", self.t("status"), self.t("finding"), self.t("reason")], rows))
        else:
            self.report.add(Paragraph(self.t("none")))

    def annex(self) -> None:
        bundle, analysis = self.bundle, self.pack.analysis
        self.report.add(Heading(self.t("h_annex")), Heading(self.t("h_filters"), 3),
                        Bullets([self.t("filter_statistical"), self.t("filter_robustness"),
                                 self.t("filter_interpretability"), self.t("filter_expert")]))
        rows = [[f["id"], self.t("st_" + f["status"])] + [
            self.t("fs_" + f["filters"][name]["status"])
            for name in ("statistical", "robustness", "interpretability", "expert")]
            for f in bundle.findings]
        self.report.add(Table(["Id", self.t("status"), self.t("f_statistical"),
                               self.t("f_robustness"), self.t("f_interpretability"),
                               self.t("f_expert")], rows, self.t("c_filters")))

        settings: list[list[str]] = [["seed", str(bundle.registry["seed"])]]
        for section in ("segmentation", "anomalies", "topics"):
            for name, value in getattr(analysis, section).model_dump().items():
                if (isinstance(value, dict | list) and not value) or value is None:
                    continue
                shown = ", ".join(str(v) for v in value) if isinstance(value, list | tuple) \
                    else ", ".join(value) if isinstance(value, dict) else str(value)
                settings.append([f"{section}.{name}", shown])
        self.report.add(Heading(self.t("h_parameters"), 3),
                        Table([self.t("parameter"), self.t("value")], settings,
                              self.t("c_parameters")))

        self.report.add(Heading(self.t("h_steps"), 3),
                        Table([self.t("step"), self.t("operations")],
                              [[step, str(count)] for step, count in bundle.journal_steps.items()],
                              self.t("c_steps"), numeric_columns=[1]))
        self.report.add(Heading(self.t("h_quality"), 3))
        self.table(bundle.get("data_quality_audit"), [("checkpoint", "checkpoint", "text"),
                                                      ("value", "count", "count")],
                   self.t("c_quality"))
        merged = sum(item.report.merged_categories for item in bundle.tables.values())
        self.report.add(Heading(self.t("h_disclosure"), 3),
                        Paragraph(self.t("disclosure_text", merged=merged,
                                         withheld=bundle.withheld_cells, tables=len(bundle.tables),
                                         double=2 * bundle.min_cell)))
        registry = bundle.registry
        software = [["polisight", registry["code_version"]], ["python", registry["python"]]]
        software += [[name, str(version)] for name, version in sorted(registry["libraries"].items())]
        self.report.add(Heading(self.t("h_software"), 3),
                        Table([self.t("component"), self.t("version")], software,
                              self.t("c_software"), verbatim=True))


def build_report(bundle: ExportBundle, pack: Pack, lang: str) -> Report:
    """The report of a run in one language, as format-independent blocks."""
    builder = _Builder(bundle, pack, lang)
    builder.report.kept = words_of_others(
        pack.title, pack.policy.model_dump(mode="json"), pack.evaluation.model_dump(mode="json"),
        bundle.accepted_texts,
        [[f.get(key) for key in ("name", "review", "document")] for f in bundle.findings])
    if bundle.matrix:
        return build_by_question(builder, pack, lang)
    builder.front()
    if pack.has_registry:               # the population reached: only for a study with a list of units
        builder.findings()
        builder.texts()
        builder.structure()
        builder.atypical()
        builder.dynamics()
        builder.free_text()
        builder.coverage()
    effects.add_effects(builder.report, bundle, lang)
    add_value(builder.report, bundle, lang)
    add_texts(builder.report, bundle, lang)
    builder.limits()
    builder.annex()
    return builder.report
