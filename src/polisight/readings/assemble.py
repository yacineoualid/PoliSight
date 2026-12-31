"""The text of each evaluation question, section by section, as one reader may see it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from polisight.core.evaluation import MECHANISM
from polisight.core.pack import Pack
from polisight.evaluation.theory import theory_view
from polisight.readings import rules
from polisight.readings.how import how_it_works
from polisight.readings.store import basis, load_points, load_texts
from polisight.readings.template import MAX_NEXT, SECTIONS, TITLES, WORDED, points_of, template_of

RELEASED = ("accepted", "edited")


def verdicts(answers: list[dict[str, Any]]) -> dict[str, str]:
    return {d["design"]: d["verdict"] for a in answers for d in a["possible"]}


def _by_rules(section: str, chosen: list[dict[str, Any]], answer: dict[str, Any], pack: Pack,
              lang: str) -> list[dict[str, Any]]:
    template = template_of(answer["type"], pack.readings.templates)
    if section == "brief":
        return rules.brief(chosen, pack, lang)
    if section == "observed":
        return rules.observed(chosen, pack, lang, template.max_observed)
    points = points_of(template.id, pack.policy.kind, pack.readings)[:MAX_NEXT]
    return [{"text": rules.pick(p.text, lang), "cites": [], "mention": "", "point": p.id} for p in points]


def reading(answer: dict[str, Any], pack: Pack, run_dir: Path, limits: list[dict[str, Any]], lang: str, *,
            sure: dict[str, str], every: dict[str, dict[str, Any]], inside: bool, candidates: bool
            ) -> dict[str, Any]:
    """The text of one question. `inside`: for an analyst or a reviewer, with the drafts that wait.
    `candidates`: results that await a reviewer are named, as in the reports, which show them."""
    template = template_of(answer["type"], pack.readings.templates)
    changes = pack.readings.templates.get(template.id)
    left_out = set(changes.leave_out) if changes else set()
    chosen = rules.choose(answer) if answer["state"] == "answered" else []
    waiting = rules.waiting(answer) if inside and answer["state"] == "awaiting" else []
    status = {"validated", "not_credible", *(["candidate"] if inside or candidates else [])}
    shown = [f for f in answer["findings"] if f["status"] in status]
    findings, stored = {f["id"]: f for f in chosen or waiting}, load_texts(run_dir)
    out: dict[str, Any] = {"question": answer["question"], "template": template.id, "language": lang,
                           "title": rules.pick(template.title, lang), "state": answer["state"],
                           "sections": []}
    for name in SECTIONS:
        section: dict[str, Any] = {"id": name, "title": rules.pick(TITLES[name], lang), "by": "rules"}
        if name == "state":                             # only of a question without an accepted answer
            if answer["state"] == "answered":
                continue
            section["items"] = rules.unanswered(answer, lang)
        elif name == "certainty":
            found = rules.certainty(chosen, sure, every, lang) if chosen else None
            if answer["state"] in ("not_credible", "not_retained"):
                found = rules.failed(answer["findings"], lang)
            if found is None:
                continue
            section |= found
        elif name == "cannot":
            # Of a description, only the limits of the results that the text can cite: it has dozens.
            most = 1 + template.max_observed
            section["items"] = rules.cannot((chosen or shown)[:most] if answer["described"] else shown,
                                            limits, lang, template) if shown else []
            if not section["items"]:
                continue
        else:
            if name in left_out or not (chosen or waiting):
                continue
            section["claims"] = _by_rules(name, chosen, answer, pack, lang) if chosen else []
            text = stored.get((answer["question"], lang, name))
            if text is not None:
                stands = text["basis"] == basis(chosen or waiting)
                claims = [{**c, "mention": rules.mentions(c["cites"], findings, lang,
                                                             bool(c.get("bare")))}
                          for c in text["claims"]]
                if chosen and stands and text["state"] in RELEASED:
                    section |= {"by": "model", "claims": claims, "model": text["model"],
                                "state": text["state"], "reviewer": text["reviewer"]}
                if inside and text["state"] != "rejected":
                    section["draft"] = {"claims": claims, "model": text["model"], "state": text["state"],
                                        "reviewer": text["reviewer"], "stands": stands,
                                        "waiting": bool(waiting)}
            if not section["claims"] and "draft" not in section:
                continue
        out["sections"].append(section)
    cited = {c for s in out["sections"] for item in s.get("claims", []) for c in item["cites"]}
    out["others"] = len([f for f in chosen if f["id"] not in cited])
    out["points"] = _points(answer["question"], template.id, pack, run_dir, lang, inside)
    return out


def _points(question: str, template: str, pack: Pack, run_dir: Path, lang: str, inside: bool
            ) -> list[dict[str, Any]]:
    """The evaluator's list next to a question. Outside, only what they chose for the report."""
    noted = load_points(run_dir).get(question, {})
    found = [{"id": p.id, "title": rules.pick(p.title, lang), "text": rules.pick(p.text, lang),
              **{k: noted.get(p.id, {}).get(k, d) for k, d in (
                  ("done", False), ("comment", ""), ("in_report", False), ("by", ""))}}
             for p in points_of(template, pack.policy.kind, pack.readings)]
    return found if inside else [p for p in found if p["in_report"]]


def readings(answers: list[dict[str, Any]], findings: list[dict[str, Any]], limits: list[dict[str, Any]],
             pack: Pack, run_dir: Path, lang: str, *, inside: bool = False, candidates: bool = False,
             ) -> dict[str, dict[str, Any]]:
    """The text of every question of a study, by question. Without a model, PoliSight's own sentences."""
    every, sure = {f["id"]: f for f in findings}, verdicts(answers)
    out = {}
    for a in answers:
        if a["type"] == MECHANISM:
            view = theory_view(pack, run_dir, findings)
            text = how_it_works(a, pack, view, every, limits, lang, sure)
            text["points"] = _points(a["question"], text["template"], pack, run_dir, lang, inside)
            out[a["question"]] = text
        else:
            out[a["question"]] = reading(a, pack, run_dir, limits, lang, sure=sure, every=every,
                                         inside=inside, candidates=candidates)
    return out


__all__ = ["RELEASED", "WORDED", "reading", "readings", "verdicts"]
