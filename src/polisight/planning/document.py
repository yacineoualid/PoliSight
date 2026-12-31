"""The protocol as a document, in English and French, from what was sealed: nothing is worked out here."""

from __future__ import annotations

from typing import Any

from polisight.planning.declared import Expected, Figure, Planned, Size, planned, words
from polisight.planning.wording import FIGURES, moment, number, role_in_words, semicolon, t
from polisight.readings.template import template_of
from polisight.reports.model import Bullets, Heading, Paragraph, Report, Table
from polisight.reports.questions import add_policy
from polisight.reports.questions import t as said_in_reports


def _between(low: float, high: float, lang: str) -> str:
    a, b = number(low, lang), number(high, lang)
    return a if a == b else t("to", lang, low=a, high=b)


def entered(figure: Figure, lang: str, percent: bool = False) -> str:
    low, high = figure.ends()
    if percent:
        return f"{_between(100 * low, 100 * high, lang)} %"
    return _between(low, high, lang)


def _unit(plan: Planned, size: Size | dict[str, Any], lang: str) -> str:
    kind, name = (size.kind, size.indicator) if isinstance(size, Size) else (size["kind"], size["indicator"])
    if kind == "share":
        return t("points", lang)
    indicator = plan.evaluation.indicator(name)
    return words(indicator.unit_label, lang) or indicator.unit


def _outcome(plan: Planned, name: str, lang: str) -> str:
    indicator = plan.evaluation.indicator(name)
    return words(indicator.label, lang) or indicator.variable


def smallest(plan: Planned, size: dict[str, Any], lang: str) -> str:
    """The smallest detectable effect in words, or why there is none."""
    if size["smallest"] is None:
        return size["why"].get(lang) or size["why"].get("en", "–")
    low, high = size["smallest"]["low"], size["smallest"]["high"]
    return f"{_between(low, high, lang)} {_unit(plan, size, lang)}".strip()


def needed(size: dict[str, Any], lang: str) -> str:
    if not size["needed"]:
        return "–"
    low, high = size["needed"]["low"], size["needed"]["high"]
    return semicolon(lang).join(f"{_between(low[k], high[k], lang)} {t(k, lang)}" for k in high)


# ---- the parts of the document ----------------------------------------------------------------------------


def _head(report: Report, sealed: dict[str, Any] | None, lang: str) -> None:
    if sealed is None:
        report.add(Paragraph(t("draft", lang), "lead"))
    else:
        mark = sealed["seal"]
        report.add(Paragraph(t("sealed", lang, at=moment(mark["at"]), by=mark["by"], number=mark["number"],
                               hash=mark["hash"]), "lead"))
        if mark["parent"]:
            report.add(Paragraph(t("amends", lang, number=mark["number"] - 1, reason=mark["reason"])))
        report.add(Paragraph(t("clock", lang), "note"))
    report.add(Paragraph(t("projection", lang), "note"))


def _questions(report: Report, plan: Planned, lang: str) -> None:
    rows = []
    for q in plan.evaluation.questions:
        rows.append([f"{q.id}. {words(q.text, lang)}", said_in_reports(q.criterion, lang),
                     _outcome(plan, q.primary_outcome, lang) if q.primary_outcome else "–",
                     semicolon(lang).join(_outcome(plan, i, lang) for i in q.secondary_outcomes) or "–",
                     ", ".join(s.by.replace("_", " ") for s in q.subgroups) or "–"])
    heads = ("question", "criterion", "primary", "secondary", "groups")
    report.add(Heading(t("h_questions", lang)), Table([t(k, lang) for k in heads], rows) if rows
               else Paragraph(t("nothing_said", lang)))


def _judged(version: dict[str, Any], question: str, design: str, lang: str) -> tuple[str, str, str]:
    """Title, verdict and reasons of the design chosen for a question."""
    said = {d["design"]: d for d in version["advice"]["designs"]}
    asked = next((q for q in version["advice"]["questions"] if q["question"] == question), None)
    if asked and asked["answerable"] and not asked["feasible"]:
        return t("on_links", lang), "–", t("on_links_why", lang)
    if not design or design not in said:
        possible = bool(asked and asked["feasible"])
        return t("not_chosen" if possible else "no_design", lang), "–", "–"
    found = said[design]
    verdict = next((d["verdict"] for d in (asked or {"feasible": []})["feasible"]
                    if d["design"] == design), "N")
    reasons = [words(found["reason"], lang), *(words(c["text"], lang) for c in found["conditions"])]
    word = said_in_reports(verdict, lang) if verdict != "N" else t("no", lang)
    return words(found["title"], lang), word, " ".join(reasons)


def _designs(report: Report, plan: Planned, content: dict[str, Any], lang: str) -> None:
    report.add(Heading(t("h_design", lang)))
    retained = next((v for v in content["versions"] if v["id"] == content["retained"]), None)
    if retained is None:
        report.add(Paragraph(t("nothing_said", lang)))
        return
    rows = [[q.id, *_judged(retained, q.id, retained["chosen"].get(q.id, ""), lang)]
            for q in plan.evaluation.questions]
    report.add(Table([t(k, lang) for k in ("question", "design", "verdict", "why")], rows))
    others = [v for v in content["versions"] if v is not retained]
    if others:
        lines = []
        for version in [retained, *others]:
            name = words(version["name"], lang) or version["id"]
            mark = f" ({t('retained', lang)})" if version is retained else ""
            for q in version["advice"]["questions"]:
                best = q["preferred"] or ""
                title, verdict, _ = _judged(version, q["question"], best, lang)
                size = next((s for s in version["advice"]["sizes"] if (s["question"], s["design"]) == (
                    q["question"], best)), None)
                lines.append([f"{name}{mark}", q["question"], title, verdict,
                              smallest(plan, size, lang) if size and size["smallest"] else "–"])
        report.add(Heading(t("h_others", lang), 3), Table(
            [t(k, lang) for k in ("version", "question", "design", "verdict", "smallest")], lines))


def _sizes(report: Report, plan: Planned, content: dict[str, Any], lang: str) -> None:
    version = next((v for v in content["versions"] if v["id"] == content["retained"]), None)
    if version is None:
        return
    declared = plan.planning.version(content["retained"])
    shown = [s for s in version["advice"]["sizes"] if version["chosen"].get(s["question"]) == s["design"]]
    report.add(Heading(t("h_size", lang)))
    if not shown:
        report.add(Paragraph(t("nothing_said", lang)))
        return
    titles = {d["design"]: d["title"] for d in version["advice"]["designs"]}
    entries = {s.indicator: s for s in declared.sizes}
    rows: list[list[str]] = []
    notes: dict[str, None] = {}
    for s in shown:
        matters = entries[s["indicator"]].matters if s["indicator"] in entries else None
        rows.append([s["question"], words(titles[s["design"]], lang), _outcome(plan, s["indicator"], lang),
                     smallest(plan, s, lang),
                     f"{entered(matters, lang)} {_unit(plan, s, lang)}".strip() if matters else "–",
                     t(s["enough"], lang) if s["enough"] else "–", needed(s, lang)])
        notes |= {words(n, lang): None for n in s["notes"]}
    heads = ("question", "design", "outcome", "smallest", "matters", "enough", "needed")
    report.add(Paragraph(t("size_note", lang)), Table([t(k, lang) for k in heads], rows, t("c_size", lang)))
    if notes:
        report.add(Bullets(list(notes)))
    figures = []
    for size in declared.sizes:
        for name in FIGURES:
            figure = getattr(size, name)
            if figure is None:
                continue
            value = entered(figure, lang, percent=name in ("level", "take_up", "loss"))
            unit = _unit(plan, size, lang) if name in ("matters", "spread") else ""
            figures.append([_outcome(plan, size.indicator, lang), t(name, lang), f"{value} {unit}".strip(),
                            figure.source])
    report.add(Table([t(k, lang) for k in ("outcome", "figure", "value", "source")], figures,
                     t("c_figures", lang)))


def _expected(file: Expected, lang: str) -> str:
    names = ("inside", "outside", "groups_inside", "groups_outside", "near", "before", "after")
    said = [f"{number(getattr(file, n), lang)} {t(n, lang)}" for n in names if getattr(file, n)]
    if file.waves > 1:
        said.append(f"{file.waves} {t('waves', lang)}")
    return semicolon(lang).join(said) or "–"


def _data(report: Report, plan: Planned, content: dict[str, Any], lang: str) -> None:
    report.add(Heading(t("h_data", lang)))
    if not content["data"]:
        report.add(Paragraph(t("nothing_said", lang)))
        return
    files = {f.id: f for f in plan.planning.version(content["retained"]).files}
    rows = [[f["description"] or f["file"], t(f"s_{f['shape']}", lang), _expected(files[f["file"]], lang),
             f["holder"] or "–", f["available"] or "–"] for f in content["data"]]
    report.add(Table([t(k, lang) for k in ("file", "holds", "expected", "holder", "available")], rows,
                     t("c_files", lang)))
    for f in content["data"]:
        whom = t("both_sides" if f["both_sides"] else "one_side", lang)
        lines = []
        for r in f["records"]:
            name = words(r["label"], lang) or r["name"].replace("_", " ")
            lines.append([f"{name} ({role_in_words(r['role'], lang)})", t(f"w_{r['when']}", lang), whom,
                          ", ".join(r["fails"]) or "–"])
        if lines:
            report.add(Table([t(k, lang) for k in ("record", "when", "whom", "fails")], lines,
                             t("c_records", lang, file=f["description"] or f["file"])))
        for gap in f["missing"]:
            report.add(Paragraph(t("missing", lang, questions=", ".join(gap["questions"]), roles=t(
                "or", lang).join(role_in_words(r, lang) for r in gap["roles"]))))


def _analyses(report: Report, plan: Planned, content: dict[str, Any], lang: str) -> None:
    report.add(Heading(t("h_analyses", lang)))
    version = next((v for v in content["versions"] if v["id"] == content["retained"]), None)
    if not content["analyses"] or version is None:
        report.add(Paragraph(t("nothing_said", lang)))
        return
    titles = {d["design"]: d["title"] for d in version["advice"]["designs"]}
    rows = [[a["question"], words(titles.get(a["method"], {}), lang) or a["method"],
             _outcome(plan, a["primary_outcome"], lang) if a["primary_outcome"] else "–",
             semicolon(lang).join(_outcome(plan, i, lang) for i in a["secondary_outcomes"]) or "–",
             ", ".join(s.replace("_", " ") for s in a["subgroups"]) or "–",
             f"{number(100 * a['alpha'], lang)} %", t(a["multiplicity"], lang)] for a in content["analyses"]]
    heads = ("question", "design", "primary", "secondary", "groups", "level_of", "several")
    report.add(Table([t(k, lang) for k in heads], rows, t("c_analyses", lang)),
               Paragraph(t("lock_note", lang)))


def _cannot(report: Report, plan: Planned, content: dict[str, Any], lang: str) -> None:
    """By rule: questions without an answer, limits that a design keeps whatever the data, effects too
    small."""
    version = next((v for v in content["versions"] if v["id"] == content["retained"]), None)
    said: dict[str, None] = {}
    for q in (version or {"advice": {"questions": []}})["advice"]["questions"]:
        if not q["answerable"]:
            reasons = " ".join(dict.fromkeys(words(b["reason"], lang) for b in q["not_feasible"]))
            said[t("no_answer", lang, question=q["question"], reasons=reasons).strip()] = None
    for q_ in plan.evaluation.questions:
        design = (version or {"chosen": {}})["chosen"].get(q_.id)
        if not design or version is None:
            continue
        limits = template_of(q_.type).cannot
        for text in limits.by_method.get(design, limits.always):
            said[words(text, lang)] = None
        for s in version["advice"]["sizes"]:
            if s["smallest"] and (s["question"], s["design"], s["indicator"]) == (
                    q_.id, design, q_.primary_outcome):
                value = f"{number(s['smallest']['high'], lang)} {_unit(plan, s, lang)}".strip()
                said[t("may_miss", lang, question=q_.id, value=value)] = None
    report.add(Heading(t("h_cannot", lang)), Bullets(list(said)) if said else
               Paragraph(t("nothing_said", lang)))


def protocol_report(content: dict[str, Any], lang: str, sealed: dict[str, Any] | None = None) -> Report:
    """`content` is what `protocol.build` wrote; `sealed` the protocol with its seal, when it has one."""
    plan = planned(content["declared"], content["title"]["en"])
    policy = plan.of(plan.planning.version(content["retained"])) if content["retained"] else plan.policy
    title = words(plan.policy.title, lang) or words(content["title"], lang)
    report = Report(title, t("subtitle", lang), lang)
    _head(report, sealed, lang)
    add_policy(report, policy, plan.evaluation.theory_of_change, lang)
    _questions(report, plan, lang)
    _designs(report, plan, content, lang)
    _sizes(report, plan, content, lang)
    _data(report, plan, content, lang)
    _analyses(report, plan, content, lang)
    report.add(Heading(t("h_calendar", lang)))
    steps = [[m.when, words(m.text, lang)] for m in plan.planning.calendar]
    apart = " : " if lang == "fr" else ": "
    report.add(Bullets([f"{when}{apart}{what}" for when, what in steps]) if steps
               else Paragraph(t("nothing_said", lang)))
    report.add(Heading(t("h_protection", lang)))
    for text in (plan.planning.protection, plan.planning.ethics):
        if words(text, lang):
            report.add(Paragraph(words(text, lang)))
    report.add(Paragraph(t("engine", lang)))
    _cannot(report, plan, content, lang)
    if sealed is None and content["open"]:
        report.add(Heading(t("h_open", lang)), Bullets([
            (f"{o['about']}{' : ' if lang == 'fr' else ': '}" if o["about"] else "") + words(o["text"], lang)
            for o in content["open"]]))
    return report
