"""The protocol: what is decided before the data, sealed with a hash and a time, and compared with what came.

A sealed protocol is never edited: an amendment is another protocol that names its parent and gives a reason.
It does not replace the analysis plan (`evaluation/plan.py`), which names real files and is locked on them.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from polisight.core.pack import Pack
from polisight.evaluation.plan import PlanEntry, diff_entries, run_lock
from polisight.methods.registry import Registry
from polisight.planning.advice import advice, analyses, check_chosen, data_to_ask
from polisight.planning.declared import Planned, PlanningError, Version

FILE = "protocol.json"
SECTIONS = ("policy", "evaluation", "economics", "planning")
FIELDS = ("inside", "outside", "before", "after", "waves")
_COUNTED = {"inside": "n_treated", "outside": "n_comparison", "before": "pre_periods",
            "after": "post_periods", "waves": "entry_dates"}


def _t(en: str, fr: str) -> dict[str, str]:
    return {"en": en, "fr": fr}


OPEN = {
    "no_question": _t("No evaluation question is written.", "Aucune question évaluative n'est rédigée."),
    "no_version": _t("No version of the evaluation is retained.",
                     "Aucune version de l'évaluation n'est retenue."),
    "refused": _t("The design chosen is not one that the table allows.",
                  "Le plan choisi n'est pas de ceux que la table permet."),
    "no_design": _t("No design is chosen.", "Aucun plan n'est choisi."),
    "unanswerable": _t("No design can answer with the data described. The protocol says so.",
                       "Aucun plan ne peut répondre avec les données décrites. Le protocole le dit."),
    "no_size": _t("The size of the study is not worked out for its main outcome.",
                  "La taille de l'étude n'est pas calculée pour son résultat principal."),
    "too_small": _t("The study may miss the effect that matters: the smallest effect it could detect is "
                    "larger.",
                    "L'étude peut passer à côté de l'effet qui compte : le plus petit effet qu'elle pourrait "
                    "détecter est plus grand."),
    "to_record": _t("The design needs something that the expected file does not record yet.",
                    "Le plan demande quelque chose que le fichier attendu n'enregistre pas encore."),
    "no_holder": _t("Nobody is named to provide or collect a file.",
                    "Personne n'est désigné pour fournir ou recueillir un fichier."),
    "no_protection": _t("Nothing is said of the protection of the data.",
                        "Rien n'est dit de la protection des données."),
}
BLOCKING = {"no_question", "no_version", "refused", "no_design"}


def build(plan: Planned, content: dict[str, Any], today: date, methods: Registry) -> dict[str, Any]:
    """Everything that the protocol says, so that a sealed one reads the same whatever PoliSight becomes."""
    retained = plan.planning.retained
    versions = [{"id": v.id, "name": v.name, "chosen": v.chosen, "advice": advice(plan, v, today, methods)}
                for v in plan.planning.versions]
    found: dict[str, Any] = {
        "schema_version": 1, "title": plan.title, "written_on": today.isoformat(),
        "declared": {k: content[k] for k in SECTIONS if content.get(k)},
        "versions": versions, "retained": retained, "data": [], "analyses": []}
    if retained:
        version = plan.planning.version(retained)
        found |= {"data": data_to_ask(plan, version, methods), "analyses": analyses(plan, version, methods)}
    found["open"] = _open(plan, found)
    return found


def _open(plan: Planned, found: dict[str, Any]) -> list[dict[str, Any]]:
    """What is still to be settled. Some of it prevents a seal; the rest is said in the protocol."""
    out: list[dict[str, Any]] = []

    def add(kind: str, about: str = "") -> None:
        out.append({"id": kind, "about": about, "text": OPEN[kind], "blocking": kind in BLOCKING})

    if not plan.evaluation.questions:
        add("no_question")
    if not found["retained"]:
        add("no_version")
        return out
    version = plan.planning.version(found["retained"])
    said = next(v for v in found["versions"] if v["id"] == version.id)["advice"]
    refused = check_chosen(plan, version, said)
    feasible = {q["question"]: q["feasible"] for q in said["questions"]}
    placed = {q["question"] for q in said["questions"] if q["answerable"] and not q["feasible"]}
    for question in plan.evaluation.questions:
        design = version.chosen.get(question.id)
        if question.id in refused:
            add("refused", question.id)
        elif question.id in placed:             # evidence on the links, once there are results: no design
            continue
        elif not feasible.get(question.id):
            add("unanswerable", question.id)
        elif not design:
            add("no_design", question.id)
        elif question.primary_outcome and design.startswith("impact."):
            size = next((s for s in said["sizes"] if (s["question"], s["design"], s["indicator"]) == (
                question.id, design, question.primary_outcome)), None)
            if size is None or (size["smallest"] is None and size.get("missing")):
                add("no_size", question.id)
            elif size["enough"] in ("no", "depends"):
                add("too_small", question.id)
    for file in found["data"]:
        if file["missing"]:
            add("to_record", file["file"])
        if not file["holder"]:
            add("no_holder", file["file"])
    if not plan.planning.protection:
        add("no_protection")
    return out


# ---- the seal ---------------------------------------------------------------------------------------------


def digest(content: dict[str, Any]) -> str:
    text = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def seal(content: dict[str, Any], by: str, *, parent: dict[str, Any] | None = None, reason: str = "",
         at: datetime | None = None) -> dict[str, Any]:
    """A protocol with its hash, its author and its time."""
    if not by.strip():
        raise PlanningError("a seal names its author")
    blocking = [item for item in content["open"] if item["blocking"]]
    if blocking:
        raise PlanningError("this protocol cannot be sealed yet: " + "; ".join(
            f"{item['about']}: {item['text']['en']}".removeprefix(": ") for item in blocking))
    if parent is not None and not reason.strip():
        raise PlanningError("an amendment gives its reason")
    if parent is not None and parent["seal"]["content"] == digest(content):
        raise PlanningError("nothing has changed since the last seal")
    moment = (at or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    mark = {"content": digest(content), "by": by.strip(), "at": moment,
            "number": parent["seal"]["number"] + 1 if parent else 1,
            "parent": parent["seal"]["hash"] if parent else None, "reason": reason.strip()}
    return {"content": content, "seal": {**mark, "hash": digest(mark)}}


def check_seal(sealed: dict[str, Any]) -> dict[str, Any]:
    """The protocol, once its hashes are worked out again."""
    mark = {k: v for k, v in sealed["seal"].items() if k != "hash"}
    if digest(sealed["content"]) != mark["content"] or digest(mark) != sealed["seal"]["hash"]:
        raise PlanningError("this protocol was changed after it was sealed")
    return sealed


def attach(run_dir: Path, history: list[dict[str, Any]]) -> None:
    """Keep with a run the protocol of its study, and the seals that came before."""
    if not history:
        return
    target = run_dir / "evaluation" / FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    last = check_seal(history[-1])
    target.write_text(json.dumps({**last, "history": [h["seal"] for h in history]}, indent=1, sort_keys=True,
                                 ensure_ascii=False) + "\n", encoding="utf-8")


def of_run(run_dir: Path) -> dict[str, Any] | None:
    path = run_dir / "evaluation" / FILE
    return check_seal_of_run(json.loads(path.read_text(encoding="utf-8"))) if path.is_file() else None


def check_seal_of_run(found: dict[str, Any]) -> dict[str, Any]:
    check_seal({"content": found["content"], "seal": found["seal"]})
    return found


def planned_before(run_dir: Path, pack: Pack) -> list[dict[str, Any]]:
    """The analyses of the protocol, to start the analysis plan from: those whose file arrived."""
    found = of_run(run_dir)
    entries: list[dict[str, Any]] = found["content"]["analyses"] if found else []
    return [e for e in entries if e["dataset"] in pack.datasets]


# ---- expected and found -----------------------------------------------------------------------------------


def _count(name: str, facts: dict[str, Any], least: int) -> int | str:
    """A number of units under the minimum cell is not given. Periods and dates are not units."""
    value = int(facts.get(_COUNTED[name]) or 0)
    return f"<{least}" if name in ("inside", "outside") and 0 < value < least else value


def _periods_of_series(facts: dict[str, Any], name: str) -> int:
    return int(facts["series_points_before" if name == "before" else "series_points_after"])


def compared(found: dict[str, Any], run_dir: Path, least: int) -> dict[str, Any]:
    """What the protocol expected and what the data hold; then its analyses and those of the locked plan."""
    content = found["content"]
    version = Version.model_validate(next(
        v for v in content["declared"]["planning"]["versions"] if v["id"] == content["retained"]))
    path = run_dir / "evaluation" / "advice.json"
    said = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    files = []
    for file in version.files:
        facts = (said or {}).get("facts", {}).get(file.id)
        rows = []
        for name in FIELDS:
            expected = getattr(file, name)
            if facts is None or expected is None or file.shape in ("documents", "contributions"):
                continue
            if name == "waves" and file.shape not in ("unit_panel", "place_panel"):
                continue
            real = _count(name, facts, least) if file.shape != "time_series" else \
                _periods_of_series(facts, name)
            rows.append({"what": name, "expected": expected, "found": real, "same": real == expected})
        files.append({"file": file.id, "description": file.description, "arrived": facts is not None,
                      "rows": rows})
    return {"files": files if said else [], "designs": _designs(content, version, said),
            "analyses": _changed(content, run_dir), "locked": run_lock(run_dir) is not None}


def _designs(content: dict[str, Any], version: Version, said: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The design of each question: verdict and smallest detectable effect, then and now."""
    if said is None:
        return []
    then = next(v for v in content["versions"] if v["id"] == version.id)["advice"]
    asked = {q["question"]: q for q in said["questions"]}
    now = {d["design"]: d for d in said["designs"]}
    primary = {q["id"]: q.get("primary_outcome") for q in content["declared"]["evaluation"]["questions"]}
    out = []
    for question, design in sorted(version.chosen.items()):
        if question not in asked or design not in now:
            continue
        before = next((q for q in then["questions"] if q["question"] == question), None)
        size = next((s for s in then["sizes"] if (s["question"], s["design"], s["indicator"]) == (
            question, design, primary.get(question))), None)
        verdict = {d["design"]: d["verdict"] for d in asked[question]["feasible"]}.get(design, "N")
        reason: dict[str, str] = next(
            (b["reason"] for b in asked[question]["not_feasible"] if b["design"] == design), {})
        real = (now[design].get("minimum_detectable_effect") or {}).get("in_outcome_units")
        scale = 100 if size and size["kind"] == "share" else 1
        out.append({"question": question, "design": design, "title": now[design]["title"],
                    "expected": next((d["verdict"] for d in (before or {"feasible": []})["feasible"]
                                      if d["design"] == design), "N"),
                    "found": verdict, "reason": reason, "kind": size["kind"] if size else "",
                    "smallest": size["smallest"] if size else None,
                    "smallest_found": None if real is None else real * scale})
    return out


def _changed(content: dict[str, Any], run_dir: Path) -> list[dict[str, Any]]:
    lock = run_lock(run_dir)
    if lock is None:
        return []
    before = [PlanEntry.model_validate(e) for e in content["analyses"]]
    return [{"what": what, "question": key[0], "method": key[1], "fields": fields}
            for what, key, fields in diff_entries(before, lock.plan.entries)]
