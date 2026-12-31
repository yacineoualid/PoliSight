"""The text of a question on how a policy works, from the evidence placed on the theory of change.

docs/SPEC_PHASE4.md, section 5.2. Every sentence is of a closed list, but for the reason that a person gave
and a reviewer accepted. No model words it, no link is given a score, and the scale stops at "with
reservations": no design has estimated a link.
"""

from __future__ import annotations

from typing import Any

from polisight.core.pack import Pack
from polisight.evaluation.theory import STATES, Evidence, View, links_of
from polisight.readings import rules
from polisight.readings.rules import FRAGILE, RESERVED, SCALE, pick, say
from polisight.readings.template import MAX_NEXT, SECTIONS, TITLES, points_of, template_of

_SAYS = {"supports": "supports", "against": "against", "unsettled": "leaves"}
OPEN = ("unexamined", "contradicted", "mixed", "unsettled")


def reason(evidence: Evidence, lang: str) -> str:
    """The reason in the language of the reader, or as it was written."""
    text = evidence.why.get(lang) or evidence.why.get("en") or next(iter(evidence.why.values()))
    return text if text.endswith((".", "!", "?")) else f"{text}."


def link_in_words(name: str, pack: Pack, lang: str) -> str:
    said = {node.id: pick(node.text, lang) for node in pack.evaluation.theory_of_change.nodes}
    source, _, target = name.partition(">")
    return say("how_link", lang, source=said[source], target=said[target])


def _short(name: str) -> str:
    return name.replace(">", " → ")


def _join(names: list[str], lang: str) -> str:
    return (" ; " if lang == "fr" else "; ").join(names)


def _brief(view: View, links: list[str], pack: Pack, findings: dict[str, dict[str, Any]], lang: str
           ) -> list[dict[str, Any]]:
    out = []
    for state in reversed(STATES):
        mine = [name for name in links if view.links[name] == state]
        if mine:
            cites = list(dict.fromkeys(e.finding for name in mine for e in view.on(name)))
            out.append({"text": say(f"how_{state}", lang, links=_join(
                [link_in_words(name, pack, lang) for name in mine], lang)), "cites": cites,
                "mention": rules.mentions(cites, findings, lang, bare=True)})
    return out


def _observed(view: View, links: list[str], pack: Pack, findings: dict[str, dict[str, Any]], lang: str
              ) -> list[dict[str, Any]]:
    factors = {f.id: pick(f.text, lang) for f in pack.evaluation.theory_of_change.external_factors}
    out = []
    for evidence in [e for target in (*links, *factors) for e in view.on(target)]:
        why = reason(evidence, lang)
        if evidence.target in factors:
            text = say(f"how_factor_{_SAYS[evidence.says]}", lang, factor=factors[evidence.target], why=why)
        else:
            text = say(f"how_{_SAYS[evidence.says]}", lang, link=link_in_words(evidence.target, pack, lang),
                       why=why)
        out.append({"text": text, "cites": [evidence.finding],
                    "mention": rules.mentions([evidence.finding], findings, lang)})
    return out


def own_step(finding: dict[str, Any], sure: dict[str, str], every: dict[str, dict[str, Any]]) -> int:
    """How sure one piece of evidence is by itself, on the scale of the texts."""
    if finding.get("family") in (None, "descriptive") and finding["kind"] != "segment_structure":
        return RESERVED                             # a description that passed its filters and was accepted
    found = rules.certainty([finding], sure, every, "en")
    return next(step for step, (name, _) in SCALE.items() if found is None or name == found["step"])


def _certainty(view: View, links: list[str], findings: dict[str, dict[str, Any]], sure: dict[str, str],
               lang: str) -> dict[str, Any]:
    open_, weak = [name for name in links if view.links[name] in OPEN], []
    for name in links:
        steps = {own_step(findings[e.finding], sure, findings) for e in view.on(name) if e.says == "supports"}
        if view.links[name] == "supported" and steps == {FRAGILE}:
            weak.append(name)
    step = FRAGILE if open_ or weak else RESERVED
    reasons = [say("how_no_design", lang)]
    reasons += [say(key, lang, links=_join([_short(n) for n in names], lang))
                for key, names in (("how_open", open_), ("how_weak", weak)) if names]
    return {"step": SCALE[step][0], "label": pick(SCALE[step][1], lang), "reasons": reasons}


def how_it_works(answer: dict[str, Any], pack: Pack, view: View, findings: dict[str, dict[str, Any]],
                 limits: list[dict[str, Any]], lang: str, sure: dict[str, str]) -> dict[str, Any]:
    """The text of one question of this type, in the form of the others (`assemble.reading`)."""
    theory = pack.evaluation.theory_of_change
    template = template_of(answer["type"], pack.readings.templates)
    changes = pack.readings.templates.get(template.id)
    left_out = set(changes.leave_out) if changes else set()
    links = links_of(theory, answer["nodes"])
    answered = answer["state"] == "answered"
    said = _observed(view, links, pack, findings, lang) if answered else []
    unexamined = [name for name in links if view.links[name] == "unexamined"]
    factors = [pick(f.text, lang) for f in theory.external_factors if view.factors[f.id] == "unexamined"]
    contents: dict[str, dict[str, Any]] = {}
    if answered:
        cited = [findings[e.finding] for name in (*links, *view.factors) for e in view.on(name)]
        contents = {
            "brief": {"claims": _brief(view, links, pack, findings, lang)},
            "observed": {"claims": said[:template.max_observed]},
            "certainty": _certainty(view, links, findings, sure, lang),
            "cannot": {"items": [*(pick(text, lang) for text in template.cannot.always),
                                 *rules.cannot(list({f["id"]: f for f in cited}.values()), limits, lang)]}}
    else:
        contents["state"] = {"items": rules.unanswered(answer, lang)}
    ahead = {"how_next": [link_in_words(n, pack, lang) for n in unexamined], "how_next_factor": factors}
    following = [say(key, lang, links=_join(names, lang)) for key, names in ahead.items() if names]
    points = points_of(template.id, pack.policy.kind, pack.readings)[:max(0, MAX_NEXT - len(following))]
    if links and (following or answered):
        contents["next"] = {"claims": [{"text": text, "cites": [], "mention": ""} for text in following] + [
            {"text": pick(p.text, lang), "cites": [], "mention": "", "point": p.id} for p in points]}
    return {"question": answer["question"], "template": template.id, "language": lang,
            "title": pick(template.title, lang), "state": answer["state"],
            "others": max(0, len(said) - template.max_observed),
            "sections": [{"id": name, "title": pick(TITLES[name], lang), "by": "rules", **contents[name]}
                         for name in SECTIONS if name in contents and name not in left_out]}
