"""The report of a study that declares evaluation questions (docs/SPEC_PHASE2.md, section 14.3).

Same blocks and same figures as the rest of the reports, in the order of the questions. A study without
questions keeps the report of phase 1.
"""

from __future__ import annotations

import json
from typing import Any

from polisight.core.evaluation import LEVELS, TheoryOfChange
from polisight.core.french import words_of_others
from polisight.core.pack import Pack
from polisight.core.policy import PolicySpec
from polisight.core.rules import describe
from polisight.disclosure.export import ExportBundle
from polisight.evaluation.answers import by_question
from polisight.evaluation.theory import theory_view
from polisight.readings.assemble import readings as readings_of
from polisight.reports import charts, effects, texts, value
from polisight.reports.effects import t as effect_text
from polisight.reports.model import Bullets, Figure, Heading, Paragraph, Report, Table
from polisight.reports.theory import add_theory, shows_evidence

LIVE, BROKEN = {"candidate", "validated"}, {"not_credible"}
T: dict[str, tuple[str, str]] = {
    "subtitle": ("Evaluation report, by evaluation question",
                 "Rapport d'évaluation, par question évaluative"),
    "reading_questions": (
        "Results are given question by question. A result that a reviewer has not accepted yet is called "
        "a candidate; a result that failed a decisive check is called not credible and supports nothing.",
        "Les résultats sont donnés question par question. Un résultat qu'un relecteur n'a pas encore "
        "accepté est dit candidat ; un résultat qui échoue à un contrôle décisif est dit non crédible et "
        "n'appuie rien."),
    "h_summary": ("Answers in brief", "Réponses en bref"),
    "summary_note": ("Only results that a reviewer accepted are quoted here.",
                     "Seuls les résultats acceptés par un relecteur sont cités ici."),
    "h_policy": ("The policy", "La politique évaluée"),
    "h_theory": ("Theory of change", "Théorie du changement"),
    "theory_note": ("How the policy is expected to work, as declared by the evaluators. It is a set of "
                    "hypotheses, not a result.",
                    "La façon dont la politique est censée agir, telle que les évaluateurs l'ont déclarée. "
                    "C'est un ensemble d'hypothèses, non un résultat."),
    "c_theory": ("What leads to what, and on which assumption",
                 "Ce qui mène à quoi, et sous quelle hypothèse"),
    "external": ("Factors outside the policy:", "Facteurs extérieurs à la politique :"),
    "h_matrix": ("Evaluation matrix", "Matrice d'évaluation"),
    "c_matrix": ("Questions, indicators, designs and results", "Questions, indicateurs, plans et résultats"),
    "h_unanswered": ("Questions that could not be answered", "Questions restées sans réponse"),
    "all_answerable": ("The data declared allow a method for every question.",
                       "Les données déclarées permettent une méthode pour chaque question."),
    "c_unanswered": ("What prevents an answer, and what would allow one",
                     "Ce qui empêche de répondre, et ce qui le permettrait"),
    "why": ("Why not", "Pourquoi"), "change": ("What would allow it", "Ce qui le permettrait"),
    "h_reach": ("Who the policy reaches", "Qui la politique atteint"),
    "h_other": ("Other results", "Autres résultats"),
    "other_note": ("Results that are attached to no evaluation question.",
                   "Résultats qui ne sont rattachés à aucune question évaluative."),
    "h_methods": ("Methods used", "Méthodes utilisées"),
    "c_methods": ("Methods, their version and their assumptions", "Méthodes, version et hypothèses"),
    "method": ("Method", "Méthode"), "version": ("Version", "Version"), "level": ("Level", "Niveau"),
    "what": ("What", "Quoi"), "leads": ("Leads to", "Mène à"), "assumption": ("Assumption", "Hypothèse"),
    "assumptions": ("Assumptions", "Hypothèses"), "checks": ("Checks", "Contrôles"),
    "question": ("Question", "Question"), "criterion": ("Criterion", "Critère"),
    "indicator": ("Indicator", "Indicateur"),
    "designs": ("Designs the data allow", "Plans que permettent les données"),
    "in_plan": ("In the plan", "Au plan"), "state": ("State", "État"), "results": ("Results", "Résultats"),
    "item": ("Item", "Élément"), "said": ("Declared", "Déclaré"),
    "kind": ("Kind", "Nature"), "covers": ("Who or what it covers", "Qui ou quoi est couvert"),
    "rule": ("Rule", "Règle"), "announced": ("Announced", "Annoncée"), "start": ("Start", "Début"),
    "end": ("End", "Fin"), "phases": ("Phases", "Phases"),
    "mechanism": ("How it is assigned", "Mode d'attribution"),
    "objectives": ("Objectives", "Objectifs"), "expected": ("Expected results", "Résultats attendus"),
    "events": ("Other events in the period", "Autres événements de la période"),
    "undeclared": ("not declared", "non déclaré"),
    "asked_outcome": ("Outcome", "Résultat étudié"), "asked_data": ("Data", "Données"),
    "design": ("Design used", "Plan d'évaluation utilisé"),
    "verdict": ("Verdict of the advisor", "Verdict du conseil"),
    "c_question": ("{id}: how the question was handled", "{id} : comment la question a été traitée"),
    "written": ("This text was written by PoliSight from the accepted results.",
                "Ce texte a été rédigé par PoliSight à partir des résultats acceptés."),
    "drafted": ("Drafted by a local language model ({model}) and accepted by {name}: {sections}. The rest "
                "was written by PoliSight.",
                "Rédigé par un modèle de langue local ({model}) et accepté par {name} : {sections}. Le reste "
                "a été rédigé par PoliSight."),
    "others": ("This text leaves out {n} other accepted results on this question.",
               "Ce texte ne reprend pas {n} autres résultats acceptés sur cette question."),
    "h_noted": ("Points noted by the evaluators", "Points relevés par les évaluateurs"),
    "h_detail": ("Detailed results", "Résultats détaillés"),
    "see_reach": ("The description of the population answers this question: see “{chapter}”. {n} of its "
                  "results were accepted by a reviewer.",
                  "La description de la population répond à cette question : voir « {chapter} ». {n} de ses "
                  "résultats ont été acceptés par un relecteur."),
    "see_value": ("Details in “{chapter}”.", "Détails dans « {chapter} »."),
    "see_above": ("Given under question {id}.", "Donné à la question {id}."),
    "F": ("feasible", "possible"), "C": ("feasible on conditions", "possible sous conditions"),
    "primary": ("primary", "principal"), "secondary": ("secondary", "secondaire"),
    # What the study says on a question.
    "answered": ("answered", "réponse apportée"),
    "awaiting": ("results await a reviewer", "résultats en attente d'un relecteur"),
    "not_credible": ("no credible result", "aucun résultat crédible"),
    "not_retained": ("results not retained in review", "résultats non retenus à l'examen"),
    "unanswerable": ("cannot be answered with the data declared",
                     "sans réponse possible avec les données déclarées"),
    "no_method": ("no method available in this version", "aucune méthode disponible dans cette version"),
    "pending_method": ("a design is feasible; its method is not installed",
                       "un plan est possible ; sa méthode n'est pas installée"),
    "can_be_run": ("not worked on yet", "pas encore traitée"),
    "planned": ("planned, not run yet", "prévue, pas encore exécutée"),
    "not_planned": ("not planned", "non prévue"),
    # Vocabularies of the intake and of the framework.
    "relevance": ("Relevance", "Pertinence"), "coherence": ("Coherence", "Cohérence"),
    "effectiveness": ("Effectiveness", "Efficacité"), "efficiency": ("Efficiency", "Efficience"),
    "impact": ("Impact", "Impact"), "sustainability": ("Sustainability", "Durabilité"),
    "l_input": ("Inputs", "Moyens"), "l_activity": ("Activities", "Activités"),
    "l_output": ("Outputs", "Réalisations"), "l_outcome": ("Outcomes", "Résultats"),
    "l_impact": ("Impacts", "Impacts"),
    "k_programme": ("programme", "programme"), "k_regulation": ("regulation", "réglementation"),
    "k_tax_or_transfer": ("tax or transfer", "impôt ou transfert"),
    "k_investment": ("investment", "investissement"), "k_information": ("information", "information"),
    "k_service": ("service", "service"),
    "a_randomised": ("drawn at random", "tirage au sort"),
    "a_threshold": ("a threshold decides", "un seuil décide"),
    "a_phased_rollout": ("rolled out in phases", "déploiement par phases"),
    "a_application_and_selection": ("application and selection", "candidature et sélection"),
    "a_place_based": ("by place", "par lieu"), "a_universal": ("everyone", "tout le monde"),
}


def t(key: str, lang: str, **values: object) -> str:
    found = T[key][0 if lang == "en" else 1]
    return found.format(**values) if values else found


def _pick(text: dict[str, str] | None, lang: str) -> str:
    return (text or {}).get(lang) or (text or {}).get("en", "")


def add_policy(report: Report, policy: PolicySpec, theory: TheoryOfChange | None, lang: str) -> None:
    """The policy as declared, and how it is expected to work. Also used by a protocol, before any data."""
    blank = t("undeclared", lang)
    report.add(Heading(t("h_policy", lang)))
    title, summary = _pick(policy.title, lang), _pick(policy.summary, lang)
    if title or summary:
        report.add(Paragraph(". ".join(part.rstrip(". ") for part in (title, summary) if part) + "."))
    rows = [[t("kind", lang), blank if policy.kind == "undeclared" else t(f"k_{policy.kind}", lang)]]
    if policy.applies_to is not None:
        eligibility = policy.applies_to.eligibility
        rows.append([t("covers", lang), _pick(eligibility.text, lang) or _pick(
            policy.applies_to.entity.get("label"), lang) or blank])
        if eligibility.rule is not None:
            rows.append([t("rule", lang), describe(eligibility.rule, lang)])
    timing, mechanism = policy.timing, policy.assignment.mechanism
    days = (("announced", timing.announced), ("start", timing.start), ("end", timing.end))
    rows += [[t(name, lang), str(day)] for name, day in days if day]
    if timing.phases:
        rows.append([t("phases", lang), "; ".join(
            f"{p.start}" + (f" ({_pick(p.covers, lang)})" if p.covers else "") for p in timing.phases)])
    rows.append([t("mechanism", lang), blank if mechanism == "undeclared" else t(f"a_{mechanism}", lang)])
    for name, listed in (("objectives", policy.objectives), ("expected", policy.intended_outcomes)):
        if listed:
            rows.append([t(name, lang), "; ".join(_pick(item.text, lang) for item in listed)])
    if policy.concurrent_events:
        rows.append([t("events", lang), "; ".join(f"{e.date}: {_pick(e.text, lang)}"
                                                  for e in policy.concurrent_events)])
    report.add(Table([t("item", lang), t("said", lang)], rows))
    if theory is None or not theory.nodes:
        return
    said = {node.id: _pick(node.text, lang) for node in theory.nodes}
    caption = t("h_theory", lang)
    columns = [(t(f"l_{level}", lang), [(n.id, said[n.id]) for n in theory.nodes if n.level == level])
               for level in LEVELS]
    drawing = charts.theory_of_change(columns, [(k.source, k.target) for k in theory.links], label=caption)
    leads: dict[str, list[Any]] = {node.id: [k for k in theory.links if k.source == node.id]
                                   for node in theory.nodes}
    rows = []
    for node in theory.nodes:
        for link in leads[node.id] or [None]:
            rows.append([t(f"l_{node.level}", lang), f"{node.id}. {said[node.id]}",
                         f"{link.target}. {said[link.target]}" if link else "–",
                         (_pick(link.assumption, lang) if link else "") or "–"])
    heads = [t(k, lang) for k in ("level", "what", "leads", "assumption")]
    report.add(Heading(caption, 3), Paragraph(t("theory_note", lang), "note"),
               Figure(drawing, caption, caption), Table(heads, rows, t("c_theory", lang)))
    if theory.external_factors:
        report.add(Paragraph(t("external", lang)),
                   Bullets([_pick(item.text, lang) for item in theory.external_factors]))


def _described(pack: Pack, dataset: str, lang: str) -> str:
    said = pack.datasets[dataset].description
    return (_pick(said, lang) if isinstance(said, dict) else said) or dataset


def _indicator(pack: Pack, name: str, lang: str) -> str:
    indicator = pack.evaluation.indicator(name)
    unit = _pick(indicator.unit_label, lang) or indicator.unit
    return (_pick(indicator.label, lang) or indicator.variable) + (f" ({unit})" if unit else "")


def _designs(answer: dict[str, Any], lang: str) -> str:
    listed = [f"{_pick(d['title'], lang)} ({t(d['verdict'], lang)})" for d in answer["possible"]]
    return "; ".join(listed) or "–"


def _matrix(report: Report, pack: Pack, answers: list[dict[str, Any]], names: dict[str, Any],
            lang: str) -> None:
    rows = []
    for a in answers:
        outcomes = "; ".join(f"{_indicator(pack, o['id'], lang)}, {t(o['role'], lang)}"
                             for o in a["outcomes"])
        planned = "; ".join(_pick(names.get(m), lang) or m for m in a["planned"])
        rows.append([t(a["criterion"], lang), f"{a['question']}. {_pick(a['text'], lang)}", outcomes or "–",
                     _designs(a, lang), planned or "–",
                     t(a["state"], lang), ", ".join(f["id"] for f in a["findings"]
                                                    if not a["described"] or f.get("questions")) or "–"])
    heads = ("criterion", "question", "indicator", "designs", "in_plan", "state", "results")
    report.add(Heading(t("h_matrix", lang)),
               Table([t(k, lang) for k in heads], rows, t("c_matrix", lang)))


def _claims(section: dict[str, Any]) -> list[str]:
    return [f"{c['text']} {c['mention']}".strip() for c in section["claims"]]


def _text(report: Report, reading: dict[str, Any], lang: str) -> None:
    """The text of a question, section by section, with who wrote it."""
    sections = reading["sections"]
    drafted = [s for s in sections if s["by"] == "model"]
    if drafted:
        report.add(Paragraph(t(
            "drafted", lang, model=", ".join(dict.fromkeys(s["model"] for s in drafted)),
            name=", ".join(dict.fromkeys(s["reviewer"] for s in drafted)),
            sections=", ".join(f"“{s['title']}”" if lang == "en" else f"« {s['title']} »" for s in drafted)),
            "note"))
    elif any(s["id"] == "brief" for s in sections):
        report.add(Paragraph(t("written", lang), "note"))
    report.kept += words_of_others([s.get("claims") for s in drafted],
                                   [p["comment"] for p in reading["points"]])
    for section in sections:
        if section["id"] == "certainty":
            report.add(Heading(f"{section['title']}{' : ' if lang == 'fr' else ': '}{section['label']}", 4))
            if section["reasons"]:
                report.add(Bullets(section["reasons"]))
            continue
        report.add(Heading(section["title"], 4))
        if section["id"] == "brief":
            report.add(Paragraph(" ".join(_claims(section))))
        else:
            report.add(Bullets(section["items"] if "items" in section else _claims(section)))
    if reading["others"]:
        report.add(Paragraph(t("others", lang, n=reading["others"]), "note"))
    if reading["points"]:
        report.add(Heading(t("h_noted", lang), 4), Bullets(
            [f"{p['text']} {p['comment']}".strip() for p in reading["points"]]))


def _summary(report: Report, answers: list[dict[str, Any]], readings: dict[str, dict[str, Any]],
             lang: str) -> None:
    report.add(Heading(t("h_summary", lang)), Paragraph(t("summary_note", lang), "note"))
    for a in answers:
        accepted = [f for f in a["findings"] if f["status"] == "validated"]
        brief = next((s for s in readings[a["question"]]["sections"] if s["id"] == "brief"), None)
        if brief is not None:
            said = " ".join(_claims(brief))
        elif accepted:
            said = t("see_reach", lang, chapter=t("h_reach", lang), n=len(accepted))
        else:
            said = t(a["state"], lang)
            said = said[0].upper() + said[1:] + "."
        report.add(Heading(f"{a['question']}. {_pick(a['text'], lang)}", 3), Paragraph(said))


def _finding(report: Report, bundle: ExportBundle, f: dict[str, Any], lang: str, level: int) -> None:
    """A result with everything it has to be read with."""
    report.add(Heading(f"{f['id']} ({effect_text(f['status'], lang)})", level),
               Paragraph(f["statement"]["text"][lang]))
    if f["status"] in BROKEN:
        report.add(Paragraph(effect_text("not_note", lang), "note"))
    if f.get("impact"):
        effects.detail(report, f, lang)
    elif f.get("simulation"):
        report.add(Paragraph(value.t("rules_note", lang), "note"))
        value.simulation(report, bundle, f, lang)
    elif f.get("cost"):
        chapter = "h_value" if f["cost"]["basis"] == "finding" else "h_scenarios"
        report.add(Paragraph(t("see_value", lang, chapter=value.t(chapter, lang)), "note"))


def _findings(report: Report, bundle: ExportBundle, found: list[dict[str, Any]], lang: str,
              level: int) -> None:
    quoted = [f for f in found if f.get("document")]
    themes = [f for f in found if f.get("qualitative")]
    alone = [f for f in found if not f.get("document") and not f.get("qualitative")]
    if any(f.get("impact") for f in alone):
        report.add(Paragraph(effect_text("lead", lang), "note"))
    for f in sorted(alone, key=lambda f: f["status"] in BROKEN):
        _finding(report, bundle, f, lang, level)
    if quoted:
        texts.documents(report, quoted, lang, level)
    if themes:
        texts.voices(report, bundle, themes, lang, level)


def _results(report: Report, bundle: ExportBundle, pack: Pack, answers: list[dict[str, Any]],
             readings: dict[str, dict[str, Any]], names: dict[str, Any], lang: str) -> None:
    """Criterion by criterion, question by question: the text, then the results. A result is given in full
    once."""
    given: dict[str, str] = {}
    criterion = ""
    for a in answers:
        if a["criterion"] != criterion:
            criterion = a["criterion"]
            report.add(Heading(t(criterion, lang)))
        report.add(Heading(f"{a['question']}. {_pick(a['text'], lang)}", 3))
        rows = [[t("state", lang), t(a["state"], lang)]]
        if a["outcomes"]:
            rows.append([t("asked_outcome", lang), "; ".join(
                f"{_indicator(pack, o['id'], lang)}, {t(o['role'], lang)}" for o in a["outcomes"])])
            rows.append([t("asked_data", lang), ", ".join(dict.fromkeys(
                _described(pack, o["dataset"], lang) for o in a["outcomes"]))])
        if a["planned"]:
            rows.append([t("design", lang), "; ".join(_pick(names.get(m), lang) or m for m in a["planned"])])
        shown = [d for d in a["possible"] if d["design"] in a["planned"]] or a["possible"]
        if shown:
            rows.append([t("verdict", lang), " ".join(
                f"{_pick(d['title'], lang)}: {t(d['verdict'], lang)}. " + " ".join(
                    [_pick(d["reason"], lang), *(_pick(c["text"], lang) for c in d["conditions"])])
                for d in shown)])
        _text(report, readings[a["question"]], lang)
        report.add(Heading(t("h_detail", lang), 4))
        report.add(Table([t("item", lang), t("said", lang)], rows, t("c_question", lang, id=a["question"])))
        found = [f for f in a["findings"] if f["status"] in LIVE | BROKEN and f.get("questions")]
        for f in [f for f in found if f["id"] in given]:
            report.add(Paragraph(f"{f['id']}. {f['statement']['text'][lang]} "
                                 + t("see_above", lang, id=given[f["id"]])))
        _findings(report, bundle, [f for f in found if f["id"] not in given], lang, 4)
        given |= {f["id"]: a["question"] for f in found if f["id"] not in given}
        if a["described"] and not found:
            accepted = sum(f["status"] == "validated" for f in a["findings"])
            report.add(Paragraph(t("see_reach", lang, chapter=t("h_reach", lang), n=accepted)))
    rest = [f for f in bundle.findings if f.get("family") not in (None, "descriptive", "cost")
            and f["id"] not in given and f["status"] in LIVE | BROKEN]
    if rest:
        report.add(Heading(t("h_other", lang)), Paragraph(t("other_note", lang), "note"))
        _findings(report, bundle, rest, lang, 3)


def _unanswered(report: Report, answers: list[dict[str, Any]], lang: str) -> None:
    report.add(Heading(t("h_unanswered", lang)))
    rows = []
    for a in answers:
        if a["state"] not in ("unanswerable", "no_method", "pending_method"):
            continue
        for blocked in a["blocked"] or [None]:
            rows.append([f"{a['question']}. {_pick(a['text'], lang)}",
                         f"{_pick(blocked['title'], lang)}: {_pick(blocked['reason'], lang)}" if blocked
                         else f"{t(a['state'], lang)}. {a['reason']}".strip(),
                         (_pick(blocked["remedy"], lang) if blocked else "") or "–"])
    report.add(Table([t(k, lang) for k in ("question", "why", "change")], rows, t("c_unanswered", lang))
               if rows else Paragraph(t("all_answerable", lang)))


def _methods(report: Report, bundle: ExportBundle, specs: dict[str, Any], lang: str) -> None:
    """Methods that produced a result: version, assumptions, checks and their thresholds."""
    used = {f["method"]["id"]: f["method"]["version"] for f in bundle.findings if f.get("method")}
    rows = []
    for name in sorted(used):
        spec = specs.get(name)
        if spec is None:                                   # a plug-in that is no longer installed
            rows.append([name, used[name], "–", "–"])
            continue
        checks = []
        for d in spec.diagnostics:
            kind, limit = next(iter(d.threshold.items()))
            checks.append(f"{_pick(dict(d.text), lang)} ({effect_text(kind, lang)} {effects.figure(limit)}"
                          + (f", {effect_text('notice', lang)}" if d.on_fail == "warning" else "") + ")")
        rows.append([_pick(dict(spec.title), lang), used[name],
                     " ".join(_pick(dict(a.text), lang) for a in spec.assumptions) or "–",
                     "; ".join(checks) or "–"])
    if rows:
        report.add(Heading(t("h_methods", lang), 3), Table(
            [t(k, lang) for k in ("method", "version", "assumptions", "checks")], rows, t("c_methods", lang)))


def build_by_question(builder: Any, pack: Pack, lang: str) -> Report:
    """The report of a study with questions. `builder` holds the sections that phase 1 wrote."""
    from polisight.methods.registry import load_registry
    from polisight.planning.since import add_since

    report: Report = builder.report
    bundle: ExportBundle = builder.bundle
    specs = {spec.id: spec for spec in load_registry().specs()}
    names = {name: dict(spec.title) for name, spec in specs.items()}
    path = bundle.run_dir / "evaluation" / "advice.json"
    advice = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    view = theory_view(pack, bundle.run_dir, bundle.findings)
    answers = by_question(pack, bundle.matrix, bundle.findings, advice, view)
    names |= {d["design"]: d["title"] for d in (advice or {}).get("designs", [])}
    report.subtitle = t("subtitle", lang)
    builder.front(kind=t("reading_questions", lang))
    texts_of = readings_of(answers, bundle.findings, bundle.limits, pack, bundle.run_dir, lang,
                           candidates=True)
    _summary(report, answers, texts_of, lang)
    theory = pack.evaluation.theory_of_change
    documented = shows_evidence(pack, view)
    add_policy(report, pack.policy, None if documented else theory, lang)
    if documented:
        add_theory(report, theory, view, bundle.findings, lang)
    _matrix(report, pack, answers, names, lang)
    add_since(report, bundle.run_dir, names, pack.privacy.min_cell, lang)
    _results(report, bundle, pack, answers, texts_of, names, lang)
    _unanswered(report, answers, lang)
    builder.texts()
    if pack.has_registry and any(item.name for item in bundle.tables.values()):
        report.add(Heading(t("h_reach", lang)))
        first = len(report.blocks)
        builder.population()
        for block in report.blocks[first:]:
            if isinstance(block, Heading):
                block.level += 1
    value.add_value(report, bundle, lang, rules=False)
    effects.add_deviations(report, bundle, lang)
    builder.limits()
    builder.annex()
    _methods(report, bundle, specs, lang)
    live = [f for f in bundle.findings if f.get("impact") and f["status"] in LIVE]
    effects.add_checklist(report, live, lang)
    return report
