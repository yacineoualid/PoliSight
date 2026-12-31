"""Where a run stands and what comes next: one answer for the menu, the overview and the page of studies.

It reads what is already decided (the plan, the reviews, the signature) and decides nothing. A step is a page
to open, never a judgement on the study."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from polisight.core.pack import Pack
from polisight.methods.registry import applicable, load_registry

# The page that each step opens, and the role that it waits for. Labels: `next_*` in `web/src/i18n.tsx`.
STEPS: dict[str, tuple[str, str]] = {
    "lock_plan": ("plan", "analyst"), "wait": ("plan", "analyst"), "repair_plan": ("plan", "analyst"),
    "decide": ("findings", "reviewer"), "sign_off": ("findings", "reviewer"),
    "read": ("reports", ""), "answer": ("exchange", "reviewer"),
}


def pending(findings: Iterable[dict[str, Any]]) -> int:
    """How many findings wait for the reviewer. Those that another check still holds back do not."""
    earlier = ("statistical", "robustness", "interpretability")
    return sum(1 for f in findings if f["status"] == "candidate"
               and not any(f["filters"][name]["status"] == "pending" for name in earlier))


def can_be_planned(pack: Pack, proposed: bool) -> bool:
    """Whether the study asks something that only a locked plan may answer."""
    if proposed:
        return True
    asked = {question.type for question in pack.evaluation.questions}
    return any(spec.needs_locked_plan and asked & set(spec.answers) and applicable(spec, pack)[0]
               for spec in load_registry().specs())


def stage(findings: list[dict[str, Any]], *, plan: str, signed: bool, received: bool = False
          ) -> dict[str, Any]:
    """`plan` is none, open, running, stopped or locked."""
    waits = pending(findings)
    if received:
        step = "decide" if waits else "answer"
    elif signed:
        step = "read"
    elif plan in ("open", "running", "stopped"):
        step = {"open": "lock_plan", "running": "wait", "stopped": "repair_plan"}[plan]
    elif waits:
        step = "decide"
    else:
        step = "sign_off" if findings else ""
    page, role = STEPS.get(step, ("", ""))
    return {"plan": plan, "pending": waits, "signed": signed, "next": step, "page": page, "role": role}
