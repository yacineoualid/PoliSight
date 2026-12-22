"""Pack schema migration (docs/SPEC_PHASE2.md, section 3.1).

A version 1 pack is upgraded in memory when it is loaded. The file is never
rewritten, so its content hash, and with it the identity of its runs, is unchanged.
"""

from __future__ import annotations

import copy
from typing import Any

CURRENT = 2
PHASE2_SECTIONS = ("policy", "datasets", "evaluation", "designs")
REGISTRY_DATASET = "study"


def _registry_dataset(raw: dict[str, Any]) -> dict[str, Any]:
    roles: dict[str, Any] = {}
    cohort = raw.get("cohort") or {}
    if cohort.get("variable"):
        roles["entry_period"] = cohort["variable"]
    equity = [name for name in raw.get("equity_dimensions", []) if name != roles.get("entry_period")]
    if equity:
        roles["equity_dimension"] = equity
    return {"shape": "unit_cross_section", "registry": True, "roles": roles}


def upgrade_pack(raw: dict[str, Any]) -> dict[str, Any]:
    """Return the version 2 equivalent of a pack document. The input is not modified."""
    version = raw.get("schema_version")
    if version not in (1, CURRENT):
        raise ValueError(f"unsupported schema_version {version}")
    out = copy.deepcopy(raw)
    if version == 1:
        present = [name for name in PHASE2_SECTIONS if name in out]
        if present:
            raise ValueError(f"sections {present} need schema_version 2")
        context = out.get("policy_context") or {}
        policy = {key: context[key] for key in ("instruments", "actors", "jurisdiction") if key in context}
        objectives = context.get("objectives") or []
        policy["objectives"] = [
            item
            if isinstance(item, dict) and "id" in item
            else {"id": f"O{i}", "text": item if isinstance(item, dict) else {"en": str(item)}}
            for i, item in enumerate(objectives, start=1)
        ]
        out["policy"] = policy
        out["schema_version"] = CURRENT
    datasets = out.setdefault("datasets", {})
    if out.get("population") and not any(d.get("registry") for d in datasets.values()):
        if REGISTRY_DATASET in datasets:
            raise ValueError(f"dataset `{REGISTRY_DATASET}` is reserved for the unit registry")
        datasets[REGISTRY_DATASET] = _registry_dataset(out)
    return out
