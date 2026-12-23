"""Evidence packs: the only thing a language model receives (docs/SPEC.md, section 5.3).

A pack is built from the released findings of a run (zone C, `exports/findings.json`),
which already passed the disclosure gate, and the gate is applied once more here. It
holds aggregates only: no unit identifier, no row, no free-text value. `numeric_index`
is the closed list of figures that a generated text may use, each tied to the finding
it belongs to.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from polisight.core.pack import Pack
from polisight.disclosure.export import release_findings
from polisight.llm.client import TABLE_CHARS, room
from polisight.llm.effects import of_finding
from polisight.llm.numbers import extract, shown
from polisight.llm.schema import TASKS

SCHEMA_VERSION = 1
SCHEMA_VERSION_EFFECTS = 2   # packs that hold at least one impact finding
PROMPT_OVERHEAD_TOKENS = 1400

FAMILIES: dict[str, tuple[str, ...]] = {
    "structure": ("segment_structure", "segment_profile"),
    "exposure": ("exposure_asymmetry",),
    "vigilance": ("anomaly_profile", "method_artefact"),
    "dynamics": ("cohort_dynamic", "survival_signal"),
    "text": ("topic", "topic_trend", "language_mix"),
    "accountability": ("selection_contrast", "data_quality"),
    "effects": ("impact_estimate", "impact_subgroup"),
    "value": ("simulation_result", "cost_result"),
    "documents": ("document_evidence",),
    "voices": ("qualitative_theme",),
}
MUST_SAY = {"static": ("static simulation", "simulation statique"), "scenario": ("scenario", "scénario"),
            # A theme counts contributions: it is not a share of the population.
            "contributions": ("contributions", "contributions")}
TASK_KINDS: dict[str, tuple[str, ...] | None] = {
    "segment_naming": FAMILIES["structure"],
}


class EvidenceError(ValueError):
    """An evidence pack cannot be built."""


def _statuses(include_candidates: bool) -> set[str]:
    # Rejected structures are never narrated. Method artefacts and candidates are sent only
    # when the caller says the text is for review before expert validation.
    return {"validated", "candidate", "artefact"} if include_candidates else {"validated"}


def _slim(finding: dict[str, Any], language: str) -> dict[str, Any]:
    text = finding["statement"].get("text", {})
    statistics = []
    for s in finding["statistics"]:
        if s.get("suppressed") or s.get("value") is None:
            statistics.append({"id": s["id"], "name": s["name"], "group": s.get("group", ""),
                               "withheld": True})
        else:
            statistics.append({k: s.get(k) for k in
                               ("id", "name", "group", "value", "unit", "numerator_n", "denominator_n")})
    effect = of_finding(finding)
    slim = {
        "id": finding["id"], "kind": finding["kind"], "status": finding["status"],
        "functions": finding["functions"],
        "statement": text.get(language) or text.get("en", ""),
        "subject": finding.get("subject", {}),
        "statistics": statistics,
        "filters": {name: value["status"] for name, value in finding.get("filters", {}).items()},
        "limits": finding.get("limits", []),
        "expert_questions": finding.get("expert_questions", []),
    }
    if effect is not None:
        slim["effect"] = {**effect, "validated": finding["status"] == "validated"}
    # A phrase that any claim citing the finding has to hold.
    if finding.get("simulation"):
        slim["must_say"] = "static"
    elif (finding.get("cost") or {}).get("basis") == "assumption":
        slim["must_say"] = "scenario"
    elif finding.get("qualitative"):
        slim["must_say"] = "contributions"
    return slim


def _index(findings: list[dict[str, Any]], limits: list[dict[str, Any]],
           context: dict[str, float]) -> list[dict[str, Any]]:
    index: list[dict[str, Any]] = []
    for limit in limits:   # figures quoted by a limit belong to that limit
        text = " ".join(str(limit.get(key, "")) for key in ("limit", "incidence", "mitigation"))
        for value in dict.fromkeys(number.value for number in extract(text)):
            index.append({"ref": f"{limit['id']}#text", "value": value, "unit": "", "finding": limit["id"]})
    for f in findings:
        for s in f["statistics"]:
            if s.get("withheld"):
                continue
            whose = {"name": s["name"], "group": s.get("group", "")}
            index.append({"ref": s["id"], "value": s["value"], "unit": s.get("unit", ""),
                          "finding": f["id"], **whose})
            for key, tag in (("numerator_n", "n"), ("denominator_n", "d")):
                if s.get(key) is not None:
                    index.append({"ref": f"{s['id']}#{tag}", "value": s[key], "unit": "",
                                  "finding": f["id"], **whose})
        # Parameters quoted by the deterministic statement (thresholds, numbers of detectors).
        seen = {entry["value"] for entry in index if entry["finding"] == f["id"]}
        for number in extract(f["statement"]):
            value = number.value
            if value not in seen:
                seen.add(value)
                index.append({"ref": f"{f['id']}#text", "value": value, "unit": "", "finding": f["id"]})
    index.extend({"ref": f"context#{name}", "value": value, "unit": "", "finding": None}
                 for name, value in context.items())
    return index


def _years(*objects: Any) -> list[int]:
    found = re.findall(r"(?<![\d.,])(?:19|20)\d{2}(?![\d.,]\d)", json.dumps(objects, ensure_ascii=False))
    return sorted({int(y) for y in found})


def _limits(doc: dict[str, Any], language: str) -> list[dict[str, Any]]:
    out = []
    for limit in doc.get("limits", []):
        entry = {"id": limit["id"], "family": limit.get("family", ""),
                 "limit": limit.get(f"limit_{language}") or limit.get("limit", "")}
        for key in ("incidence", "mitigation"):
            if limit.get(key):
                entry[key] = limit[key]
        out.append(entry)
    return out


def segments_of(findings: list[dict[str, Any]]) -> list[str]:
    found = set()
    for f in findings:
        segment = f.get("subject", {}).get("segment")
        if isinstance(segment, str):
            found.add(segment)
        found |= {s["group"] for s in f["statistics"] if re.fullmatch(r"S\d+", str(s.get("group", "")))}
    return sorted(found, key=lambda s: int(s[1:]) if s[1:].isdigit() else 0)


def render(pack: dict[str, Any]) -> str:
    """Compact text form of an evidence pack, as it is written in the prompt."""
    lines = ["POLICY CONTEXT"]
    context = pack["policy_context"]
    lines += [f"- objective: {o}" for o in context.get("objectives", [])]
    lines += [f"- instrument: {i.get('description', i) if isinstance(i, dict) else i}"
              + (f" (variable `{i['variable']}`)" if isinstance(i, dict) and i.get("variable") else "")
              for i in context.get("instruments", [])]
    lines += [f"- actor: {a}" for a in context.get("actors", [])]
    lines += ["", "VARIABLES"]
    lines += [f"- `{v['name']}` (block {v['block']}): {v['meaning']}" for v in pack["variables"]]
    named = sorted({m for f in pack["findings"] for s in f["statistics"]
                    for m in re.findall(r"^S\d+\b", str(s.get("group") or ""))}, key=lambda x: int(x[1:]))
    if named:
        lines += ["", "SEGMENTS", f"- {', '.join(named)}: groups of similar units, formed by the analysis. "
                  "S stands for segment and for nothing else: write \"segment S1\"."]
    lines += ["", "FINDINGS"]
    for f in pack["findings"]:
        lines.append(f"FINDING {f['id']} [{f['kind']}; {f['status']}; functions: "
                     f"{', '.join(f['functions'])}]")
        lines.append(f"statement: {f['statement']}")
        subject = {k: v for k, v in f["subject"].items() if k != "structure"}
        if subject:
            lines.append(f"subject: {json.dumps(subject, ensure_ascii=False, sort_keys=True)}")
        for s in f["statistics"]:
            whose = re.sub(r"^S(?=\d+\b)", "segment S", str(s["group"]))      # "S3" alone: a stage?
            label = s["name"] + (f", {whose}" if whose else "")
            if s.get("withheld"):
                lines.append(f"  {s['id']} {label}: withheld (minimum cell)")
                continue
            counts = ""
            if s.get("numerator_n") is not None and s.get("denominator_n") is not None:
                counts = f" ({s['numerator_n']} of {s['denominator_n']})"
            elif s.get("denominator_n") is not None:
                counts = f" (of {s['denominator_n']})"
            unit = f" {s['unit']}" if s["unit"] else ""
            lines.append(f"  {s['id']} {label} = {s['value']:g}{unit}{counts}")
        if f.get("effect"):
            e, lang = f["effect"], pack["language"]
            lines.append(f"EFFECT design: \"{e['design'].get(lang) or e['design']['en']}\"; interval: "
                         f"{', '.join(e['interval_refs'])}; period: "
                         f"{' to '.join(v for v in e['period'].values() if v)}; population: "
                         f"{e['population'].get(lang) or e['population']['en']}; "
                         f"{'effect detected' if e['detected'] else 'no effect was detected'}")
            lines += [f"assumes: {a.get(lang) or a['en']}" for a in e["assumptions"]]
        if f.get("must_say"):
            lines.append(f"CONDITION: a claim that cites this finding holds the words "
                         f"\"{MUST_SAY[f['must_say']][0 if pack['language'] == 'en' else 1]}\"")
        if f["limits"]:
            lines.append(f"limits: {', '.join(f['limits'])}")
        lines.append("")
    lines.append("LIMITS")
    for limit in pack["limits"]:
        extra = "".join(f" | {key}: {limit[key]}" for key in ("incidence", "mitigation") if key in limit)
        lines.append(f"LIMIT {limit['id']} [{limit['family']}]: {limit['limit']}{extra}")
    if pack.get("question"):
        lines += ["", f"QUESTION: {pack['question']}"]
    return shown("\n".join(lines))


def _pack(doc: dict[str, Any], pack: Pack, task: str, language: str, findings: list[dict[str, Any]],
          part: str, question: str | None) -> dict[str, Any]:
    min_cell = int(doc.get("min_cell", pack.privacy.min_cell))
    context = {"min_cell": float(min_cell)}
    if pack.cohort is not None and pack.cohort.term_years:
        context["term_years"] = float(pack.cohort.term_years)
    limits = _limits(doc, language)
    body: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "study_id": doc.get("study_id", pack.id), "run_id": doc.get("run_id", ""),
        "task": task, "part": part, "language": language,
        "policy_context": pack.policy_context,
        "variables": [{"name": d.variable, "block": d.block,
                       "meaning": d.transformation + (f"; {d.note}" if d.note else "")}
                      for d in pack.dictionary],
        "limits": limits,
        "rules": {"min_cell": min_cell, "citation": "required"},
        "disclosure": {"checked": True, "min_cell": min_cell},
    }
    if question:
        body["question"] = question
    return complete(body, findings, context)


def complete(body: dict[str, Any], findings: list[dict[str, Any]],
             context: dict[str, float]) -> dict[str, Any]:
    """The pack that holds these findings, with everything that follows from them."""
    effects, limits = any("effect" in f for f in findings), body["limits"]
    body = {
        **body, "schema_version": SCHEMA_VERSION_EFFECTS if effects else SCHEMA_VERSION,
        "findings": findings, "numeric_index": _index(findings, limits, context),
        "years": _years(findings, limits, body["policy_context"]), "segments": segments_of(findings),
        "rules": {**body["rules"], "causal_wording": "impact_findings_only" if effects else "forbidden"}}
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return {"pack_id": digest[:16], **body}


def halves(evidence: dict[str, Any]) -> list[dict[str, Any]]:
    """The same pack in two, for a model that could not finish its answer. Empty with a single finding."""
    findings = evidence["findings"]
    if len(findings) < 2:
        return []
    context = {str(e["ref"]).removeprefix("context#"): e["value"] for e in evidence["numeric_index"]
               if str(e["ref"]).startswith("context#")}
    body = {k: v for k, v in evidence.items() if k != "pack_id"}
    middle = (len(findings) + 1) // 2
    return [complete({**body, "part": f"{evidence.get('part', 'all')}.{number}"}, chosen, context)
            for number, chosen in enumerate((findings[:middle], findings[middle:]), 1)]


def build_evidence(doc: dict[str, Any], pack: Pack, task: str, language: str = "en", *,
                   include_candidates: bool = False, question: str | None = None,
                   context_tokens: int = 8192) -> list[dict[str, Any]]:
    """Evidence packs of one task, split by family of findings when one pack would be too large.

    `doc` is the content of `exports/findings.json`. Validated findings only, unless
    `include_candidates` is set (text for review before expert validation).
    """
    if task not in TASKS:
        raise EvidenceError(f"unknown task `{task}`")
    min_cell = int(doc.get("min_cell", pack.privacy.min_cell))
    if min_cell < pack.privacy.min_cell:
        raise EvidenceError("the findings were released under a smaller minimum cell than the pack's")
    released = release_findings(doc["findings"], min_cell)   # the gate, once more
    kinds = TASK_KINDS.get(task)
    statuses = _statuses(include_candidates)
    chosen = [_slim(f, language) for f in released
              if f["status"] in statuses and (kinds is None or f["kind"] in kinds)
              # A result of a phase 2 family reaches a model only once a reviewer has accepted it,
              # whatever the caller asks.
              and (f.get("family") in (None, "descriptive") or f["status"] == "validated")]
    if task == "limits":
        # The register is drafted limit by limit; findings are not needed and are not sent.
        return [_pack(doc, pack, task, language, [], "all", question)] if doc.get("limits") else []
    if not chosen:
        return []
    budget = room(context_tokens, PROMPT_OVERHEAD_TOKENS, TABLE_CHARS)
    whole = _pack(doc, pack, task, language, chosen, "all", question)
    if len(render(whole)) <= budget:
        return [whole]
    packs = []
    family_of = {kind: name for name, kinds_ in FAMILIES.items() for kind in kinds_}
    groups: dict[str, list[dict[str, Any]]] = {}
    for f in chosen:
        groups.setdefault(family_of.get(f["kind"], "other"), []).append(f)
    for name, members in groups.items():
        batch: list[dict[str, Any]] = []
        number = 1
        for f in members:
            trial = _pack(doc, pack, task, language, [*batch, f], name, question)
            if batch and len(render(trial)) > budget:
                packs.append(_pack(doc, pack, task, language, batch, f"{name}-{number}", question))
                batch, number = [], number + 1
            batch.append(f)
        label = name if number == 1 else f"{name}-{number}"
        packs.append(_pack(doc, pack, task, language, batch, label, question))
    return packs


def scan_pack(pack: dict[str, Any]) -> list[str]:
    """Independent check of an evidence pack: no small cell, no unit-level key."""
    problems = []
    min_cell = pack["rules"]["min_cell"]
    for f in pack["findings"]:
        for s in f["statistics"]:
            if s.get("withheld"):
                if "value" in s or "numerator_n" in s:
                    problems.append(f"{s['id']}: withheld statistic carries a value")
                continue
            n, d = s.get("numerator_n"), s.get("denominator_n")
            cells = [n, d, d - n if n is not None and d is not None else None]
            if any(c is not None and 0 < c < min_cell for c in cells):
                problems.append(f"{s['id']}: cell below {min_cell}")
    text = json.dumps(pack, ensure_ascii=False)
    for key in ("unit_id", "pseudonym", "rows", "records"):
        if f'"{key}"' in text:
            problems.append(f"key `{key}` is not allowed in an evidence pack")
    return problems
