"""Wording rules applied to generated text: causal wording and labelling.

The method describes structures; it never measures an effect. A sentence that states
or implies that the policy produced a change is rejected, in English, French and
Arabic. So is a sentence that calls units or segments fraudulent, suspect or failing,
or that attaches a right or an eligibility to a segment.

The linter is a list of patterns, deliberately strict. A negated form passes ("this does
not establish an effect"); so does the vocabulary of evaluation design ("impact
evaluation", "stock effect"). Words that name a particular policy come from the study
pack. A pattern linter can be bypassed by a contorted sentence: this is one guardrail
among several, and the text stays a draft until a reviewer accepts it.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Issue:
    rule: str      # causal | labelling | rights
    detail: str    # the pattern family that matched
    excerpt: str   # the sentence


_I = re.IGNORECASE

NEGATORS = {
    "not", "no", "never", "nothing", "cannot", "neither", "nor", "without", "none",
    "pas", "aucun", "aucune", "sans", "ni", "non", "jamais", "rien", "nul", "nulle", "ne", "n",
    "لا", "لم", "لن", "ليس", "ليست", "دون", "بدون", "غير",
}
NEGATION_WINDOW = 12
# A sentence that proposes to test or estimate an effect does not claim one.
INQUIRY = {"test", "assess", "evaluate", "estimate", "tester", "évaluer", "estimer", "mesurer"}

# Vocabulary of method and evaluation design that contains a causal word without making a claim.
ALLOWED = re.compile(
    r"impact evaluations?|[ée]valuations? d['’]impact|counterfactual (design|method|approach)e?s?"
    r"|causal (inference|design|method)s?|inf[ée]rence causale|m[ée]thodes? causales?"
    r"|(stock|launch|composition|cohort|selection|calendar|size) effects?"
    r"|effets? de (stock|composition|lancement|s[ée]lection|cohorte|calendrier|taille)"
    r"|method failures?|failures? of the (method|detector)|[ée]chec de la m[ée]thode"
    r"|تقييم الأثر", _I)

POLICY_TERMS = {
    "en": ["policy", "scheme", "programme", "program", "measure", "instrument", "intervention",
           "support", "subsidy", "funding", "financing", "grant"],
    "fr": ["politique", "dispositif", "programme", "mesure", "instrument", "aide", "accompagnement",
           "financement", "subvention", "soutien"],
    "ar": ["السياسة", "البرنامج", "التمويل", "الدعم", "الإجراء", "الجهاز"],
}

_CHANGE_VERBS = (
    r"increas(?:es|ed)|rais(?:es|ed)|reduc(?:es|ed)|improv(?:es|ed)|boost(?:s|ed)|doubl(?:es|ed)"
    r"|tripl(?:es|ed)|creat(?:es|ed)|generat(?:es|ed)|stimulat(?:es|ed)|accelerat(?:es|ed)"
    r"|strengthen(?:s|ed)|foster(?:s|ed)|enabl(?:es|ed)|help(?:s|ed)"
    r"|augmente(?:nt)?|a augment[ée]|accro[iî]t|accroissent|r[ée]duit|r[ée]duisent|am[ée]liore(?:nt)?"
    r"|stimule(?:nt)?|double(?:nt)?|renforce(?:nt)?|acc[ée]l[èe]re(?:nt)?|cr[ée]e(?:nt)?"
    r"|g[ée]n[èe]re(?:nt)?|favorise(?:nt)?"
    r"|يزيد|تزيد|زاد|زادت|يرفع|ترفع|رفع|يحسن|تحسن|يخفض|يعزز|تعزز|عزز|ضاعف|يضاعف"
)

# (family, pattern, negation can excuse it)
_CAUSAL: list[tuple[str, re.Pattern[str], bool]] = [
    ("causal verb", re.compile(
        r"\bcaus(?:e|es|ed|ing)\b|\b(?:leads?|led|leading) to\b|\bresult(?:s|ed|ing)? in\b"
        r"|\bbring(?:s|ing)? about\b|\bbrought about\b|\bgives? rise to\b|\bgave rise to\b"
        r"|\bentra[iî]n\w+|\bprovoqu\w+|\b(?:a|ont|avait|avaient|aura|auront) permis\b"
        r"|\bperme(?:t|ttent) (?:de|d['’]|à|aux?)\b|\bcondui(?:t|sent|sant) à\b|\bm[èe]ne(?:nt)? à\b"
        r"|\bcaus(?:e|ent|é|ée|és|ées|ait|aient)\b|\bengendr\w+"
        r"|أد[ىت]\s[^.؟!]{0,60}?إلى|[يت]ؤدي\s[^.؟!]{0,60}?إلى|تسبب\w*|سبّب|أسفر\w* عن|نتج\w* عن|ساهم\w* في"
        r"|[يت]ساهم في", _I), True),
    ("causal connector", re.compile(
        r"\bthanks to\b|\b(?:due|owing) to\b|\bbecause of\b|\bas a (?:result|consequence) of\b"
        r"|\battributable to\b|\bby virtue of\b"
        r"|\bgr[âa]ce (?:à|au|aux)\b|\bà cause d|\ben raison d|\bdu fait d|\bsous l['’]effet d"
        r"|\bimputable\w* (?:à|au|aux)\b|\bsuite (?:à|au|aux)\b"
        r"|بفضل|بسبب|نتيجة\s?ل|نتيجةً\s?ل|جراء", _I), True),
    ("impact vocabulary", re.compile(
        r"\b(?:impact|effect|effects|effectiveness|efficacy)\b[^.;]{0,25}?\b(?:of|on|upon)\b"
        r"|\b(?:has|have|had) (?:an? )?(?:\w+ )?(?:impact|effect)\b|\bimpact(?:s|ed)\b"
        r"|\b(?:impact|effets?|efficacit[ée])\b[^.;]{0,25}?\b(?:de|du|des|sur|d['’])"
        r"|\b(?:a|ont|a eu|ont eu) (?:un |des )?(?:\w+ )?(?:impact|effets?)\b|\bimpact(?:e|ent|é)\b"
        r"|(?:أثر|تأثير|آثار|فعالية)\s[^.؟!]{0,25}?(?:على|في)|[يت]ؤثر\s?(?:على|في)", _I), True),
    ("counterfactual phrasing", re.compile(
        r"\bwould (?:not )?have\b[^.]{0,80}?\b(?:without|in the absence of|had it not|otherwise)\b"
        r"|\b(?:without|in the absence of) (?:the |this |such )?\w+(?: \w+)?,?[^.]{0,60}?"
        r"\bwould (?:not )?(?:have|be)\b"
        r"|\bhad (?:it|they) not\b|\bif not for\b"
        r"|\b(?:sans|en l['’]absence d[eu']?) ?(?:le |la |les |ce |cette |l['’])?[^.]{0,60}?"
        r"\b(?:aurai|serai|n['’]aurai|ne serai)\w*"
        r"|\b(?:aurai(?:t|ent)|serai(?:t|ent)) [^.]{0,60}?\b(?:sans|en l['’]absence d)"
        r"|لولا|لو لم", _I), False),
]

_LABELLING = re.compile(
    r"\bfraud\w*|\bsuspect\w*|\bsuspicious\w*|\bfailures?\b|\bfailing\b|\bfailed\b|\bcheat\w*"
    r"|\billegitimate\b|\bundeserving\b|\babus(?:e|es|ed|ive|ing)\b|\bdishonest\w*|\bbogus\b"
    r"|\bfrauduleu\w+|\bfraude\w*|\bd[ée]faillan\w+|\b[ée]checs?\b|\btricheu\w+|\babusi\w+"
    r"|\billégitime\w*|\bdouteu\w+|\bmalhonn[êe]te\w*"
    r"|احتيال|محتال\w*|مشبوه\w*|مشتبه\w*|فاشل\w*|فشل\w*|مزيف\w*|غش", _I)

_SEGMENT = re.compile(
    r"\bS\d+\b|\bsegments?\b|\bprofiles?\b|\bprofils?\b|\bcategor(?:y|ies)\b|\bcat[ée]gories?\b"
    r"|\bclusters?\b|\bclass(?:ified|é|ée|és|ées)\b|\bgroupes?\b|\bgroups?\b|الفئة|فئات|الشريحة", _I)
_RIGHTS = re.compile(
    r"\b(?:in)?eligib\w+|\bentitle\w+|\brights\b|\bright to\b|\blos(?:e|es|ing) \w+"
    r"|\bexclu(?:d\w+|sions?|re|ent|t|e|es|s)?\b"
    r"|\bpriority access\b|\breserved? for\b|\bdisqualif\w+|\bpenali[sz]\w+|\bsanction\w*"
    r"|\bwithdraw\w*|\bden(?:y|ied|ies)\b|\bbarred\b"
    r"|\b(?:in)?[ée]ligib\w+|\bdroits?\b|\br[ée]serv[ée]\w* (?:à|aux?)\b|\bpriv[ée]\w* d|\bp[ée]nalis\w+"
    r"|\bretir\w+|\bperd(?:re|ent|ront)?\b|\bprioritaire\w*"
    r"|أهلية|حقوق|استبعاد|حرمان|يفقد|تفقد", _I)

_SPLIT = re.compile(r"(?<=[.!?؟。])\s+|\n+|(?<=[;؛])\s+")


def sentences(text: str) -> list[str]:
    return [part.strip() for part in _SPLIT.split(text) if part and part.strip()]


def _negated(sentence: str, start: int) -> bool:
    words = re.findall(r"[^\W\d_]+", sentence[:start].lower())[-NEGATION_WINDOW:]
    return any(word in NEGATORS or word.endswith("n't") for word in words) \
        or bool(re.search(r"n['’]t\b", sentence[:start][-80:], _I))


def _preceded_by(sentence: str, start: int, words: set[str]) -> bool:
    return bool(set(re.findall(r"[^\W\d_]+", sentence[:start].lower())[-4:]) & words)


def _blank_allowed(sentence: str) -> str:
    return ALLOWED.sub(lambda m: " " * len(m.group(0)), sentence)


def _policy_pattern(extra: Sequence[str]) -> re.Pattern[str]:
    terms = sorted({t.lower() for group in POLICY_TERMS.values() for t in group} |
                   {t.lower() for t in extra if t.strip()}, key=len, reverse=True)
    names = "|".join(re.escape(t) for t in terms)
    return re.compile(rf"(?<!\w)(?:{names})s?(?!\w)[^.;:!?؟]{{0,40}}?(?<!\w)(?:{_CHANGE_VERBS})(?!\w)", _I)


def causal_issues(text: str, policy_terms: Sequence[str] = ()) -> list[Issue]:
    """Sentences that state or imply that something produced a change."""
    subject = _policy_pattern(policy_terms)
    issues = []
    for sentence in sentences(text):
        scanned = _blank_allowed(sentence)
        found: str | None = None
        for family, pattern, excusable in _CAUSAL:
            for match in pattern.finditer(scanned):
                if excusable and _negated(scanned, match.start()):
                    continue
                if family == "impact vocabulary" and _preceded_by(scanned, match.start(), INQUIRY):
                    continue
                found = family
                break
            if found:
                break
        if found is None:
            agent = subject.search(scanned)
            if agent and not _negated(scanned, agent.end() - 1):
                found = "policy as the agent of a change"
        if found:
            issues.append(Issue("causal", found, sentence))
    return issues


def labelling_issues(text: str) -> list[Issue]:
    """Sentences that label units or segments, or attach a right to a segment."""
    issues = []
    for sentence in sentences(text):
        scanned = _blank_allowed(sentence)
        label = next((m for m in _LABELLING.finditer(scanned) if not _negated(scanned, m.start())), None)
        if label:
            issues.append(Issue("labelling", "a unit or a segment is given a pejorative label", sentence))
            continue
        if _SEGMENT.search(scanned):
            right = next((m for m in _RIGHTS.finditer(scanned) if not _negated(scanned, m.start())), None)
            if right:
                issues.append(Issue("rights", "a right or an eligibility is attached to a segment",
                                    sentence))
    return issues


def lint(text: str, policy_terms: Sequence[str] = ()) -> list[Issue]:
    return causal_issues(text, policy_terms) + labelling_issues(text)
