"""Causal wording, claim by claim (docs/SPEC_PHASE2.md, section 13.2).

A sentence that states an effect is refused unless the claim cites a validated impact
finding and says what that finding says: its design, its interval, its direction, its
period and its population. The checks compare strings and figures; a correct sentence
phrased freely can be refused, which is the intended side to err on.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from polisight.llm.numbers import extract, matches

_I = re.IGNORECASE
NOT_DETECTED = re.compile(
    r"\bno effect (?:was|is|has been) detected\b|\baucun effet n['’](?:a été|est) détecté\b", _I)
_UP = re.compile(
    r"\bincreas\w+|\brais(?:e|es|ed|ing)\b|\bimprov\w+|\bboost\w*|\bhigher\b|\bmore\b|\bgain\w*|\brose\b"
    r"|\baugment\w+|\baccr\w+|\bam[ée]lior\w+|\bhausse\w*|\bsup[ée]rieur\w*|\bplus [ée]lev\w+", _I)
_DOWN = re.compile(
    r"\breduc\w+|\blower\w*|\bdecreas\w+|\bfewer\b|\bless\b|\bcut\b|\bfell\b|\bdeclin\w+"
    r"|\br[ée]dui\w+|\bbaiss\w+|\bdiminu\w+|\binf[ée]rieur\w*|\bmoins\b", _I)
# Words of direction that say nothing of an effect: a cut-off, a level of education, a floor, which side of
# a threshold the units are on.
_NEUTRAL = re.compile(
    r"\bcut[- ]?offs?\b|\bhigher education\b"
    r"|\b(?:no )?(?:more|less|fewer|higher|lower) than\b(?= [^.;]{0,30}(?:cut[- ]?off|threshold))"
    r"|\b(?:au|du) moins\b|\benseignement sup[ée]rieur\b|\b[ée]tudes sup[ée]rieures\b"
    r"|\b(?:inf|sup)[ée]rieure?s? (?:ou [ée]ga(?:le?s?|ux) )?(?:à|au|aux)\b(?=[^.;]{0,30}seuil)", _I)
_ARTICLE = re.compile(r"^(?:an?|the|une?|la|le|l['’])\s*", _I)
_WIDER = re.compile(
    r"\beveryone\b|\bwhole population\b|\bentire population\b|\bnationwide\b"
    r"|\ball (?:citizens|people|units)\b|\bthe country\b"
    r"|\btoute la population\b|\bensemble de la population\b|\btout le pays\b"
    r"|\btous les (?:citoyens|habitants)\b", _I)
# An effect said to be absent. Nothing here can prove that: a study detects an effect, or does not detect one.
_SEEN = r"(?:detected|found|observed|measured|established|shown)"
_VU = r"(?:détecté|observé|mesuré|établi|constaté|trouvé)"
_ABSENT = re.compile(
    r"\b(?:had|has|have|having|with|shows?|showed|produce[sd]?|is|was|are|were) no (?:\w+ )?"
    r"(?:effect|impact)s?\b"
    rf"(?! (?:(?:was|were|is|has been|have been|could be|that could be) )?{_SEEN}\b)"
    r"|\b(?:did|does|do) not (?:have|produce|show) (?:an?|any) (?:\w+ )?(?:effect|impact)s?\b"
    r"|\bwithout (?:an?|any) (?:effect|impact)s?\b|\b(?:is|was|were|proved) ineffective\b"
    r"|\bn['’](?:y )?(?:a|ont|avait|avaient|aura)(?: eu)? (?:pas|aucun|aucune)(?: eu)? (?:d['’])?"
    rf"(?:effet|impact|incidence)s?\b(?! {_VU})"
    r"|\bsans (?:aucun )?(?:effet|impact)\b|\b(?:est|était|sont|été) inefficaces?\b", _I)
_NOT_PROOF = re.compile(
    r"\bnot (?:mean|prove|imply|show|a proof)\b|\bcannot (?:conclude|say|prove)\b|\bwhether\b"
    r"|\bne (?:signifie|prouve|veut|montre|permet) pas\b|\bne prouve\b|\bsi\b", _I)
_YEAR = re.compile(r"(?<![\d.,])(?:19|20)\d{2}(?![\d.,]\d)")


def of_finding(finding: dict[str, Any]) -> dict[str, Any] | None:
    """What a claim about this finding may say. None when it is not an impact finding."""
    impact = finding.get("impact")
    if not impact:
        return None
    values = {s["id"]: s.get("value") for s in finding["statistics"]}
    bounds = [values.get(ref) for ref in impact["uncertainty"]["interval"]]
    return {
        "design": impact["design"]["label"], "estimand": impact["estimand"]["text"],
        "population": impact["estimand"]["population"], "period": impact["estimand"]["period"],
        "estimate": values.get(impact["estimate"]), "interval_refs": impact["uncertainty"]["interval"],
        "interval": bounds, "detected": bool(impact.get("detected")),
        "plan": (finding.get("plan") or {}).get("status", "exploratory"),
        "assumptions": [a.get("label") or {"en": a["id"]} for a in impact["assumptions"]],
    }


def _states(value: float | None, text: str) -> bool:
    if value is None:
        return False
    return any(all(matches(v, decimals, float(value)) for v, decimals in reading)
               for number in extract(text) for reading in number.readings)


def denied(text: str) -> str | None:
    """Why a sentence may not say that there is no effect, or None when it does not say so."""
    for sentence in re.split(r"(?<=[.;!?])\s+", text):
        found = _ABSENT.search(sentence)
        if found and not _NOT_PROOF.search(sentence[:found.start()]):
            return (f"\"{found.group(0)}\": nothing here proves that there is no effect. Write that no "
                    "effect was detected")
    return None


def refusal(text: str, cites: Sequence[str], figures: Sequence[str], effects: dict[str, dict[str, Any]],
            *, mentioned: bool = False) -> str | None:
    """Why causal wording is not allowed in this claim, or None when it is.

    `mentioned`: PoliSight writes the design, the interval and "no effect detected" after the claim, from the
    result that it cites (docs/SPEC_PHASE3.md, section 6.2). The claim as displayed then holds them; what the
    model wrote is still judged on its direction, its population and its period.
    """
    cited = [effects[c] for c in cites if c in effects]
    if not cited:
        return "an effect may be stated only in a claim that cites a validated impact finding"
    reasons = []
    for e in cited:
        reason = _against(text, figures, e, mentioned)
        if reason is None:
            return None
        reasons.append(reason)
    return reasons[0]


def _against(text: str, figures: Sequence[str], e: dict[str, Any], mentioned: bool = False) -> str | None:
    if not e["validated"]:
        return "the impact finding cited has not been validated"
    # "the randomised experiment" names "a randomised experiment".
    if not mentioned and not any(
            label and _ARTICLE.sub("", label).lower() in text.lower() for label in e["design"].values()):
        return "the claim does not name the design of the finding, in its own words"
    if not mentioned and not all(
            ref in figures or _states(value, text)
            for ref, value in zip(e["interval_refs"], e["interval"], strict=True)):
        return "the claim does not give both bounds of the interval"
    words = _NEUTRAL.sub(" ", text)
    up, down = bool(_UP.search(words)), bool(_DOWN.search(words))
    if not e["detected"]:
        if (not mentioned and not NOT_DETECTED.search(text)) or up or down:
            return "no effect was detected: the claim must say so, and give no direction"
    elif e["estimate"] is not None and up != down and up != (e["estimate"] > 0):
        return "the direction stated is not that of the estimate"
    if _WIDER.search(text):
        return "the claim widens the population of the finding"
    span = [int(y) for y in _YEAR.findall(" ".join(str(v) for v in e["period"].values()))]
    if span and any(not min(span) <= int(y) <= max(span) for y in _YEAR.findall(text)):
        return "the claim names a year outside the period of the finding"
    return None
