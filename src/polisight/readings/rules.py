"""What PoliSight writes itself: the answer when there is no model, how sure one can be, what cannot be
concluded.

Every sentence comes from the accepted results of a question. The scale has three steps, explained in the user
guide: it speaks of the evidence behind an answer, never of the policy or of a unit.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from polisight.core.pack import Pack
from polisight.readings.figures import plain, printed
from polisight.readings.template import Template

LIVE, BROKEN = ("candidate", "validated"), ("not_credible",)
SOLID, RESERVED, FRAGILE = 3, 2, 1
SCALE: dict[int, tuple[str, dict[str, str]]] = {
    SOLID: ("solid", {"en": "Solid", "fr": "Solide"}),
    RESERVED: ("reserved", {"en": "With reservations", "fr": "Avec des réserves"}),
    FRAGILE: ("fragile", {"en": "Fragile", "fr": "Fragile"})}
KAPPA_ENOUGH = 0.80
ORDER = {"primary": 0, "secondary": 1, "none": 2, "subgroup": 3}
KINDS = ("segment_structure", "anomaly_profile", "cohort_dynamic", "survival_signal", "exposure_asymmetry",
         "topic", "segment_profile")                    # of a description, the ones a reader needs first

T: dict[str, dict[str, str]] = yaml.safe_load(
    (Path(__file__).parent / "sentences.yaml").read_text(encoding="utf-8"))


def say(key: str, lang: str, **values: object) -> str:
    text = T[key].get(lang) or T[key]["en"]
    return text.format(**values) if values else text


def pick(text: dict[str, str] | None, lang: str) -> str:
    return (text or {}).get(lang) or (text or {}).get("en", "")


def value_of(finding: dict[str, Any], name: str) -> float | None:
    found = next((s for s in finding["statistics"] if s["name"] == name and not s.get("suppressed")), None)
    return None if found is None or found.get("value") is None else float(found["value"])


def _with_unit(value: float, unit: str, lang: str) -> str:
    unit = {"percentage points": "points de pourcentage"}.get(unit, unit) if lang == "fr" else unit
    return f"{printed(value, lang)} {unit}".strip()


def role(finding: dict[str, Any]) -> str:
    return str((finding.get("plan") or {}).get("role") or "none")


def choose(answer: dict[str, Any], status: tuple[str, ...] = ("validated",)) -> list[dict[str, Any]]:
    """Results that feed a text, the most useful first: main outcome, others, then groups."""
    found = [f for f in answer["findings"] if f["status"] in status and f.get("status") != "artefact"]
    if answer["described"] and not any(f.get("questions") for f in found):
        ranked = [f for f in found if f["kind"] in KINDS]
        return sorted(ranked, key=lambda f: (KINDS.index(f["kind"]), f["id"]))
    named = [f for f in found if f.get("questions")]
    share = {f["id"]: value_of(f, "share of contributions") or 0.0 for f in named}
    return sorted(named, key=lambda f: (ORDER.get(role(f), 2), -share[f["id"]], f["id"]))


def waiting(answer: dict[str, Any]) -> list[dict[str, Any]]:
    """Results that no reviewer has decided on, and from which a draft may be asked for: descriptive ones,
    as in the other tasks of the model. An effect is never worded before it is accepted."""
    found = [f for f in answer["findings"] if f.get("family") in (None, "descriptive")]
    return choose({**answer, "findings": found}, ("validated", "candidate"))


def _separator(lang: str) -> str:
    return " ; " if lang == "fr" else "; "


def _flat(label: str) -> str:
    """No brackets inside brackets: "a randomised experiment (effect of being assigned)" in a mention."""
    return label.replace(" (", ", ").replace(")", "")


def group_of(finding: dict[str, Any], lang: str) -> str:
    """The group that a result is about, in words: `some_flag=0` is "not “some flag”".

    A light model read a code 0, then "some flag: no", as the group that has the property, and wrote the
    opposite of the result."""
    name, _, value = str(finding.get("subject", {}).get("subgroup") or "").partition("=")
    if not name:
        return ""
    name = name.replace("_", " ")
    if value in ("0", "1"):
        return say("with" if value == "1" else "without", lang, name=name)
    return f"{name}{' : ' if lang == 'fr' else ': '}{value}"


def mention(finding: dict[str, Any], lang: str, group: bool = True) -> str:
    """What has to be read with a claim that cites this result: method, interval, nature of the figure. And
    the group, unless the sentence is PoliSight's own and names it."""
    if finding.get("impact"):
        impact = finding["impact"]
        values = {s["id"]: s.get("value") for s in finding["statistics"]}
        low, high = (values.get(ref) for ref in impact["uncertainty"]["interval"])
        parts = [_flat(pick(impact["design"]["label"], lang))]
        if group and group_of(finding, lang):
            parts.append(group_of(finding, lang))
        if low is not None and high is not None:
            unit = _with_unit(1, impact["estimand"].get("unit_of_effect", ""), lang).split(" ", 1)
            widest = max(abs(low), abs(high))
            parts.append(say("interval", lang, low=printed(low, lang, widest),
                             high=printed(high, lang, widest),
                             unit=f" {unit[1]}" if len(unit) > 1 else ""))
        if not impact["detected"]:
            parts.append(say("none", lang))
        return _separator(lang).join(parts)
    if finding.get("simulation"):
        return say("static", lang)
    cost = finding.get("cost")
    if cost:
        years = "-".join(dict.fromkeys(str(y) for y in cost["horizon"]))
        frame = say("frame", lang, years=years, who=say(cost["perspective"], lang),
                    price_year=cost["price_year"], rate=printed(100 * cost["discount_rate"]["value"], lang))
        first = [say("scenario", lang)] if cost["basis"] == "assumption" else []
        return _separator(lang).join([*first, frame])
    if finding.get("qualitative"):
        return say("contributions", lang)
    return ""


def mentions(cites: list[str], findings: dict[str, dict[str, Any]], lang: str, bare: bool = False,
             group: bool = True) -> str:
    """The mentions of the results that a claim cites, with their identifiers, in brackets after it.
    `bare`: identifiers alone, for a suggestion that states no result and passes the checks without them."""
    grouped: dict[str, list[str]] = {}
    for name in dict.fromkeys(cites):
        if name in findings:
            grouped.setdefault("" if bare else mention(findings[name], lang, group), []).append(name)
    apart = _separator(lang)
    parts = [apart.join([*([said] if said else []), ", ".join(names)]) for said, names in grouped.items()]
    return f"({apart.join(parts)})" if parts else ""


def claim(text: str, cites: list[str], findings: dict[str, dict[str, Any]], lang: str) -> dict[str, Any]:
    return {"text": text, "cites": cites, "mention": mentions(cites, findings, lang, group=False)}


# ---- the answer, without a model --------------------------------------------------------------------------


def _outcome(finding: dict[str, Any], pack: Pack, lang: str) -> str:
    name = finding["impact"]["estimand"].get("outcome", "")
    for indicator in pack.evaluation.indicators:
        if name in (indicator.variable, indicator.id):
            return pick(indicator.label, lang) or indicator.variable
    return str(name)


def described(finding: dict[str, Any], lang: str) -> str:
    """The division into groups, a group and the atypical cases, without the terms of the method."""
    if finding["kind"] == "segment_structure":
        shares = [(float(s["value"]), str(s["group"])) for s in finding["statistics"]
                  if s["name"] == "segment_share" and not s.get("suppressed") and s.get("value") is not None]
        groups = value_of(finding, "segments")
        if groups is not None and shares:
            largest, smallest = max(shares), min(shares)
            return say("groups", lang, n=printed(groups, lang), largest=largest[1], smallest=smallest[1],
                       most=printed(largest[0], lang), least=printed(smallest[0], lang))
    if finding["kind"] == "segment_profile":
        size = value_of(finding, "size")
        frequent = sorted(((float(s["value"]), s["name"].removesuffix(":share_pct").replace("_", " "),
                            str(s["group"]).partition("|")[2]) for s in finding["statistics"]
                           if s["name"].endswith(":share_pct") and not s.get("suppressed")
                           and s.get("value") is not None), reverse=True)
        if size is not None and frequent:
            most, variable, value = frequent[0]
            name = f" ({finding['name']})" if finding.get("name") else ""
            return say("profile", lang, group=f"{finding['subject'].get('segment', '')}{name}",
                       size=printed(size, lang), what=f"{variable} {value}", share=printed(most, lang))
    if finding["kind"] == "anomaly_profile":
        cases, share = value_of(finding, "atypical_cases"), value_of(finding, "atypical_share")
        if cases is not None and share is not None:
            return say("atypical", lang, n=printed(cases, lang), share=printed(share, lang))
    return ""


def _cost(finding: dict[str, Any], pack: Pack, lang: str) -> str:
    """What one unit of result costs, or the net value. The frame of the calculation is in the mention."""
    cost, value = finding["cost"], {n: value_of(finding, n) for n in (
        "cost", "cost_per_unit", "cost_per_unit_low", "cost_per_unit_high", "threshold", "net_present_value",
        "net_present_value_low", "net_present_value_high", "benefit_cost_ratio")}
    text = {name: "" if x is None else printed(x, lang) for name, x in value.items()}
    if value["net_present_value"] is not None:
        return say("net", lang, value=text["net_present_value"], currency=cost["currency"],
                   low=text["net_present_value_low"], high=text["net_present_value_high"],
                   ratio=text["benefit_cost_ratio"])
    valued = pack.economics.of(cost["outcome"])
    unit = pick(valued.unit, lang) if valued else cost["outcome"]
    if value["cost_per_unit"] is not None:
        said = say("per_unit", lang, value=text["cost_per_unit"], currency=cost["currency"], unit=unit,
                   low=text["cost_per_unit_low"], high=text["cost_per_unit_high"])
    else:
        said = say("no_per_unit", lang, value=text["cost"], currency=cost["currency"], unit=unit)
    return said + (say("threshold", lang, value=text["threshold"]) if value["threshold"] is not None else "")


def short(finding: dict[str, Any], pack: Pack, lang: str) -> str:
    """One result in a sentence. The mention that follows it gives the method and the interval."""
    if finding.get("impact"):
        impact, estimate = finding["impact"], value_of(finding, "effect")
        unit = impact["estimand"].get("unit_of_effect", "")
        name, group = _outcome(finding, pack, lang), group_of(finding, lang)
        group = f" ({group})" if group else ""
        if impact["detected"] and estimate is not None:
            return say("detected", lang, outcome=name, group=group,
                       value=_with_unit(estimate, unit, lang))
        return say("undetected", lang, outcome=name, group=group)
    if finding.get("simulation"):
        enter, leave = value_of(finding, "entrants"), value_of(finding, "leavers")
        if enter is not None and leave is not None:
            said = say("moves", lang, rule=pick(finding["simulation"]["alternative"]["label"], lang),
                       enter=printed(enter, lang), leave=printed(leave, lang))
            more = next((s for s in finding["statistics"] if s["name"] == "cost_difference"
                         and not s.get("suppressed") and s.get("value") is not None), None)
            if more is None:
                return said
            amount = float(more["value"])
            way = "costs_more" if amount > 0 else "costs_less" if amount < 0 else "costs_same"
            return said + say(way, lang, value=printed(abs(amount), lang), currency=more["unit"])
    if finding.get("cost"):
        return _cost(finding, pack, lang)
    if finding.get("qualitative") and (share := value_of(finding, "share of contributions")) is not None:
        return say("theme", lang, name=pick(finding["qualitative"]["label"], lang),
                   share=printed(share, lang))
    return described(finding, lang) or plain(pick(finding["statement"]["text"], lang), lang)


def brief(chosen: list[dict[str, Any]], pack: Pack, lang: str) -> list[dict[str, Any]]:
    findings = {f["id"]: f for f in chosen}
    main = [f for f in chosen if role(f) == "primary"] or chosen[:1]
    themes = [f for f in chosen if f.get("qualitative")]
    if themes:
        shares = [(pick(f["qualitative"]["label"], lang), value_of(f, "share of contributions"))
                  for f in themes[:3]]
        listed = ", ".join(f"{name} ({printed(share, lang)} %)" for name, share in shares
                           if share is not None)
        if listed:
            return [claim(say("themes", lang, list=listed), [f["id"] for f in themes[:3]], findings, lang)]
    return [claim(short(f, pack, lang), [f["id"]], findings, lang) for f in main[:3]]


def observed(chosen: list[dict[str, Any]], pack: Pack, lang: str, most: int) -> list[dict[str, Any]]:
    """The results that the brief answer does not already give."""
    findings = {f["id"]: f for f in chosen}
    said = {c for item in brief(chosen, pack, lang) for c in item["cites"]}
    rest = [f for f in chosen if f["id"] not in said]
    return [claim(short(f, pack, lang), [f["id"]], findings, lang) for f in rest[:most]]


# ---- how sure we are --------------------------------------------------------------------------------------


def _intervals_overlap(found: list[dict[str, Any]]) -> bool:
    bounds = [(value_of(f, "interval_low"), value_of(f, "interval_high")) for f in found]
    known = [(low, high) for low, high in bounds if low is not None and high is not None]
    return not known or max(low for low, _ in known) <= min(high for _, high in known)


def _effects(found: list[dict[str, Any]], verdicts: dict[str, str], lang: str) -> tuple[int, list[str]]:
    main = [f for f in found if role(f) == "primary"] or found[:1]
    step, said = SOLID, []
    for name in dict.fromkeys(f["impact"]["design"]["id"] for f in main):
        one = next(f for f in main if f["impact"]["design"]["id"] == name)
        verdict = "F" if verdicts.get(name) == "F" else "C"
        said.append(say(f"design_{verdict}", lang, design=pick(one["impact"]["design"]["label"], lang)))
        step = min(step, SOLID if verdict == "F" else RESERVED)
    treated, others = (value_of(main[0], n) for n in ("treated_units", "comparison_units"))
    population = pick(main[0]["impact"]["estimand"].get("population"), lang)
    if population:
        said.append(say("whom", lang, population=population))
    if treated is not None and others is not None:
        said.append(say("sample", lang, treated=printed(treated, lang), others=printed(others, lang)))
    undetected = next((f for f in main if not f["impact"]["detected"]), None)
    if undetected is not None:
        said.append(say("undecided", lang))
        least = value_of(undetected, "detectable_effect")
        if least is not None:
            said.append(say("could", lang, value=_with_unit(
                least, undetected["impact"]["estimand"].get("unit_of_effect", ""), lang)))
        step = min(step, RESERVED)
    checks = {(f["impact"]["design"]["id"], d["id"]): d for f in main for d in f["impact"]["diagnostics"]
              if d["verdict"] != "not_applicable"}
    if checks:
        good = sum(d["verdict"] == "pass" for d in checks.values())
        said.append(say("checks", lang, good=good, all=len(checks)))
        noticed = list(dict.fromkeys(pick(d["label"], lang) for d in checks.values()
                                     if d["verdict"] != "pass"))
        if noticed:
            said.append(say("notice", lang, list="; ".join(noticed)))
            step = min(step, RESERVED)
    planned = all((f.get("plan") or {}).get("status") == "prespecified" for f in main)
    said.append(say("planned" if planned else "unplanned", lang))
    step = step if planned else FRAGILE
    by_outcome: dict[str, list[dict[str, Any]]] = {}
    for f in main:
        by_outcome.setdefault(str(f["impact"]["estimand"].get("outcome")), []).append(f)
    several = [g for g in by_outcome.values() if len({f["impact"]["design"]["id"] for f in g}) > 1]
    if several:
        together = all(_intervals_overlap(g) for g in several)
        said.append(say("agree" if together else "disagree", lang))
        step = step if together else FRAGILE
    return step, said


def _described(found: list[dict[str, Any]], lang: str) -> tuple[int, list[str]]:
    structure = next((f for f in found if f["kind"] == "segment_structure"), None)
    if structure is None:
        return FRAGILE, [say("no_groups", lang)]
    overlap = "L-overlap" in structure["limits"]
    said = [say("stable", lang), *([say("overlap", lang)] if overlap else [])]
    return (RESERVED if overlap else SOLID), said


def _rules(found: list[dict[str, Any]], lang: str) -> tuple[int, list[str]]:
    step, said = RESERVED, []                   # exact for the data, but behaviour is not in the data
    blocks = [f["simulation"] for f in found]
    if any(b["coverage"] != "wider" for b in blocks):
        step, said = FRAGILE, [say("narrow", lang)]
    survey = any((value_of(f, "entrants_low") is not None) for f in found)
    said += [say("sampled" if survey else "counted", lang), say("behaviour", lang)]
    if any(b["take_up"].get("source") == "assumed" for b in blocks):
        said.append(say("assumed_take_up", lang))
    return step, said


def _costs(found: list[dict[str, Any]], every: dict[str, dict[str, Any]], verdicts: dict[str, str],
           lang: str) -> tuple[int, list[str]]:
    step, said = SOLID, []
    if any(f["cost"]["basis"] == "assumption" for f in found):
        step, said = FRAGILE, [say("from_assumption", lang)]
    names = {n for f in found for n in f["cost"]["rests_on"]}
    if names:
        said.append(say("from_effect", lang))
        effects = [every[n] for n in names if n in every]
        step = min([step, *(_effects([f], verdicts, lang)[0] for f in effects)])
    entered = {str(e.get("what") or e) for f in found for e in f["cost"]["entered"]}
    if entered:
        said.append(say("entered", lang, n=len(entered)))
        step = min(step, RESERVED)
    return step, said


def _voices(found: list[dict[str, Any]], lang: str) -> tuple[int, list[str]]:
    """Never solid: a text is not what is done, and those who answer are not everybody concerned."""
    step, said = RESERVED, []
    if any(f.get("document") for f in found):
        said += [say("quoted", lang), say("provided", lang)]
    kappas = [k for f in found if f.get("qualitative")
              and (k := f["qualitative"]["agreement"].get("kappa")) is not None]
    if kappas:
        said += [say("kappa", lang, low=f"{min(kappas):.2f}", high=f"{max(kappas):.2f}"),
                 say("answered_only", lang)]
        step = RESERVED if min(kappas) >= KAPPA_ENOUGH else FRAGILE
    return step, said


def certainty(chosen: list[dict[str, Any]], verdicts: dict[str, str], every: dict[str, dict[str, Any]],
              lang: str) -> dict[str, Any] | None:
    """A step of the scale, and the reasons for it. The lowest step of the kinds of result present.

    `verdicts` gives, by design, what the advisor said of it; `every` holds the results of the run."""
    kinds = ([f for f in chosen if f.get("impact")], [f for f in chosen if f.get("simulation")],
             [f for f in chosen if f.get("cost")],
             [f for f in chosen if f.get("document") or f.get("qualitative")])
    found = []
    if kinds[0]:
        found.append(_effects(kinds[0], verdicts, lang))
    if kinds[1]:
        found.append(_rules(kinds[1], lang))
    if kinds[2]:
        found.append(_costs(kinds[2], every, verdicts, lang))
    if kinds[3]:
        found.append(_voices(kinds[3], lang))
    if not found and chosen:
        found.append(_described(chosen, lang))
    if not found:
        return None
    step = min(s for s, _ in found)
    return {"step": SCALE[step][0], "label": pick(SCALE[step][1], lang),
            "reasons": list(dict.fromkeys(reason for _, reasons in found for reason in reasons))}


# ---- what cannot be concluded -----------------------------------------------------------------------------


def failed(found: list[dict[str, Any]], lang: str) -> dict[str, Any]:
    """In place of a step, for results that no reviewer can accept or did not retain."""
    broken = [f for f in found if f["status"] in BROKEN]
    blocks = ("impact", "simulation", "cost", "qualitative")
    checks = [pick(d["label"], lang) for f in broken for block in blocks if f.get(block)
              for d in f[block].get("diagnostics", [])
              if d["verdict"] == "fail" and d["on_fail"] == "not_credible"]
    return {"step": "none", "label": say("no_credible", lang),
            "reasons": [say("failed", lang, list="; ".join(dict.fromkeys(checks)))] if checks else []}


def unanswered(answer: dict[str, Any], lang: str) -> list[str]:
    """Why a question has no answer, and what would allow one."""
    out = [say(f"state_{answer['state']}", lang)]
    for design in answer["blocked"]:
        reason, remedy = pick(design["reason"], lang), pick(design.get("remedy"), lang)
        out.append(f"{pick(design['title'], lang)}{' : ' if lang == 'fr' else ': '}{reason}"
                   + (f" {say('remedy', lang)} {remedy}" if remedy else ""))
    return out


def cannot(found: list[dict[str, Any]], limits: list[dict[str, Any]], lang: str,
           template: Template | None = None) -> list[str]:
    """What a reader must not take from the results of a question."""
    def ids(chosen: list[dict[str, Any]]) -> str:
        return ", ".join(f["id"] for f in chosen)

    out = []
    for key, chosen in (
            ("broken", [f for f in found if f["status"] in BROKEN]),
            ("undetected_not_none", [f for f in found if f["status"] in LIVE and f.get("impact")
                                     and not f["impact"]["detected"]]),
            ("outside_plan", [f for f in found if f["status"] in LIVE and f.get("impact")
                              and (f.get("plan") or {}).get("status") != "prespecified"]),
            ("unreviewed", [f for f in found if f["status"] == "candidate"])):
        if chosen:
            out.append(say(key, lang, ids=ids(chosen)))
    live = [f for f in found if f["status"] in LIVE]
    if template is not None and live:
        methods = dict.fromkeys(str((f.get("method") or {}).get("id") or "") for f in live)
        out += [pick(text, lang) for name in methods
                for text in template.cannot.by_method.get(name, template.cannot.always)]
    raised = dict.fromkeys(name for f in live for name in f["limits"])
    known = {item["id"]: item for item in limits}
    key = "limit_fr" if lang == "fr" else "limit"
    out += [f"{plain(known[name].get(key) or known[name]['limit'], lang)} ({name})" for name in raised
            if name in known]
    return list(dict.fromkeys(out))
