"""From what an analyst declares on screen to a study pack.

A draft holds declarations, never a value of the data. `to_pack` writes the same YAML that a person would;
`check` loads it, prepares the data in a temporary directory, and tells what stands in the way.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from polisight.builder.columns import plain
from polisight.core import french
from polisight.core.datasets import ROLES
from polisight.core.pack import MIN_CELL_FLOOR, Pack, PackError, load_pack
from polisight.prep.ops import validate_operations
from polisight.prep.pipeline import prepare

Text = dict[str, str]
NAME = r"^[a-z][a-z0-9_]{0,49}$"


# When a variable of the register must have been recorded, by role.
MOMENTS = {"covariate": "before", "equity_dimension": "before", "stratum": "before",
           "running_variable": "before", "treatment": "policy", "treatment_received": "policy"}


class DraftError(ValueError):
    """What is declared does not make a study yet. The message says what to change."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DraftColumn(_Model):
    header: str = Field(max_length=500)
    name: str = Field(pattern=NAME)
    use: bool = True
    type: Literal["number", "yes_no", "date", "label", "text"] = "label"
    identifier: Literal["none", "direct", "quasi"] = "none"
    role: str = ""  # a role of the dataset, or empty
    # Characteristic recorded before, what the policy gives, or result measured after. It is never assumed:
    # a result taken for a characteristic would describe the population by what the policy did to it.
    when: Literal["", "before", "policy", "after"] = ""
    description: str = Field(default="", max_length=300)  # in words: proposed from the label of the file
    yes: str = ""  # the word that means yes, when the column is not written 1 and 0
    no: str = ""

    @model_validator(mode="after")
    def _known(self) -> DraftColumn:
        if self.role and self.role not in ROLES:
            raise ValueError(f"unknown role `{self.role}`")
        if bool(self.yes) != bool(self.no):
            raise ValueError(f"`{self.name}`: give the words for yes and for no")
        return self


class DraftLink(_Model):
    """How a file is attached to the register: by a key they share, or by names written alike."""

    left: str = Field(pattern=NAME)  # variable of the register
    right: str = Field(pattern=NAME)  # variable of this file
    method: Literal["exact_key", "normalised_name"] = "exact_key"
    ignore_words: list[str] = []  # words left out when names are compared


class DraftTable(_Model):
    id: str = Field(pattern=NAME)
    file: str
    sheet: str | None = None
    skip_rows: int = Field(default=0, ge=0, le=50)  # lines above the headers
    shape: Literal["register", "linked", "unit_panel", "place_panel", "time_series", "survey",
                   "contributions"]
    description: str = Field(default="", max_length=300)
    frequency: Literal["year", "quarter", "month", "week", "day"] | None = None
    entity: Text = {}  # what a row or a unit is called
    entity_kind: Literal["place", "organisation", "person"] = "organisation"
    publication: str = Field(default="", max_length=300)  # aggregates: where they were published
    separator: Literal[",", ";", "\t", "|"] = ","
    decimal: Literal[".", ","] = "."
    encoding: Literal["utf-8", "cp1252"] = "utf-8"
    columns: list[DraftColumn] = Field(min_length=1)
    steps: list[dict[str, Any]] = []  # more cleaning, from the closed vocabulary
    link: DraftLink | None = None

    def used(self) -> list[DraftColumn]:
        return [c for c in self.columns if c.use]

    def named(self, role: str) -> list[str]:
        return [c.name for c in self.used() if c.role == role]


class Draft(_Model):
    id: str = Field(pattern=NAME)
    title: Text
    unit: Text = {}
    policy: dict[str, Any] = {}
    tables: list[DraftTable] = []
    documents: list[str] = []  # files of the evidence library
    names: str = ""  # a file with one name per line, removed from the contributions
    evaluation: dict[str, Any] = {}
    economics: dict[str, Any] = {}  # discount rate and worth of a result, each with its source
    planning: dict[str, Any] = {}  # what was expected before the data (`polisight.planning`): not in the pack
    min_cell: int = Field(default=MIN_CELL_FLOOR, ge=MIN_CELL_FLOOR, le=100)

    @model_validator(mode="after")
    def _consistent(self) -> Draft:
        ids = [t.id for t in self.tables]
        if len(ids) != len(set(ids)):
            raise ValueError("two files have the same study name")
        if sum(t.shape == "register" for t in self.tables) > 1:
            raise ValueError("a study has one register of units at most")
        for table in self.tables:
            names = [c.name for c in table.used()]
            twice = sorted({n for n in names if names.count(n) > 1})
            if twice:
                raise ValueError(f"`{table.id}`: two columns are named {twice}")
        return self


def study_identifier(title: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", plain(title).lower()).strip("_")[:40] or "study"
    return base if base[0].isalpha() else f"s_{base}"


def _conversion(column: DraftColumn) -> list[dict[str, Any]]:
    """The cleaning step that a type implies. An identifier is kept as it is written."""
    raw, name = f"{column.name}_raw", column.name
    if column.identifier == "direct" or column.type == "text":
        return []
    if column.type == "number":
        return [{"op": "to_number", "column": raw, "to": name}]
    if column.type == "date":
        return [{"op": "to_date", "column": raw, "to": name}]
    if column.type == "yes_no" and column.yes:
        words = {re.sub(r"\s+", " ", plain(word).strip().upper()): code
                 for word, code in ((column.yes, "1"), (column.no, "0"))}
        return [{"op": "normalise_label", "column": raw, "to": f"{name}_word", "aliases": words},
                {"op": "to_number", "column": f"{name}_word", "to": name}]
    if column.type == "yes_no":
        return [{"op": "to_number", "column": raw, "to": name}]
    return [{"op": "normalise_label", "column": raw, "to": name}]


def _source(table: DraftTable) -> dict[str, Any]:
    columns, steps = {}, []
    for column in table.used():
        done = _conversion(column)
        columns[f"{column.name}_raw" if done else column.name] = {"source": column.header} | (
            {"identifier": column.identifier} if column.identifier != "none" else {})
        steps += done
    file: dict[str, Any] = {"patterns": [table.file]}
    if table.sheet:
        file["sheet"] = table.sheet
    for name, default in (("separator", ","), ("decimal", "."), ("encoding", "utf-8")):
        if getattr(table, name) != default:
            file[name] = getattr(table, name)
    header = {"header": {"skip_rows": table.skip_rows}} if table.skip_rows else {}
    return {"description": table.description or table.id, "file": file, **header, "columns": columns,
            "transforms": steps + table.steps}


def _roles(columns: list[DraftColumn], *, listed: tuple[str, ...] = ("outcome", "covariate", "cost",
                                                                    "equity_dimension")) -> dict[str, Any]:
    roles: dict[str, Any] = {}
    for column in columns:
        if not column.role:
            continue
        if column.role in listed:
            roles.setdefault(column.role, []).append(column.name)
        elif column.role in roles:
            raise DraftError(f"two columns have the role `{column.role}`: {roles[column.role]} and "
                             f"{column.name}")
        else:
            roles[column.role] = column.name
    return roles


def _register(draft: Draft, table: DraftTable, pack: dict[str, Any]) -> None:
    """A list of units: what is kept, how it is encoded, and what the analysis may group on."""
    linked = [t for t in draft.tables if t.shape == "linked"]
    kept = [c for c in table.used() if c.identifier != "direct" and c.type != "text"]
    origin = {c.name: table.id for c in kept}
    steps = pack["sources"][table.id]["transforms"]
    for other in linked:
        if other.link is None:
            raise DraftError(f"`{other.id}`: say how this file is attached to the register")
        link, words = other.link, other.link.ignore_words
        for side, name in ((table, link.left), (other, link.right)):
            if name not in {c.name for c in side.used()}:
                raise DraftError(f"`{other.id}`: the link names `{name}`, which `{side.id}` does not have")
        op = {"op": "canonical_key"} if link.method == "exact_key" else {"op": "normalise_name",
                                                                         "profile": other.id}
        if link.method == "normalised_name":
            pack.setdefault("name_profiles", {})[other.id] = {
                "remove_tokens": [plain(w).upper() for w in words]}
        steps.append({**op, "column": link.left, "to": f"key_{other.id}"})
        pack["sources"][other.id]["transforms"].append({**op, "column": link.right, "to": f"key_{other.id}"})
        taken = [c for c in other.used() if c.identifier != "direct" and c.type != "text"
                 and c.name != link.right]
        clash = sorted({c.name for c in taken} & set(origin))
        if clash:
            raise DraftError(f"`{other.id}` and the register both have {clash}: rename one of them")
        pack.setdefault("linkage", []).append({
            "id": other.id, "right": other.id, "method": link.method, "left_key": f"key_{other.id}",
            "right_key": f"key_{other.id}", "take": [c.name for c in taken],
            "residual_review": link.method == "normalised_name"})
        kept += taken
        origin |= {c.name: other.id for c in taken}
    # A date is a step towards another variable, not a characteristic that can be compared.
    kept = [c for c in kept if c.type != "date"]
    unsaid = [c.name for c in kept if not c.when]
    if unsaid:
        raise DraftError(f"say when each column was recorded (before the policy, by it, or after it): "
                         f"{', '.join(unsaid)}")
    for column in kept:
        needed = MOMENTS.get(column.role)
        if needed and column.when != needed:
            raise DraftError(f"`{column.name}`: " + (
                "a characteristic that serves to compare units was recorded before the policy. One recorded "
                "later may be a consequence of it" if needed == "before" else
                "what the policy gives is recorded by the policy itself"))
    before = [c for c in kept if c.when == "before" and c.role not in ("cluster", "stratum", "entry_period")]
    if len([c for c in before if c.type in ("number", "yes_no", "label")]) < 2:
        raise DraftError("the register needs at least two characteristics recorded before the policy: the "
                         "description of the population is built on them")
    pack["population"] = table.id
    pack["unit"] = {"id": "unit", "label": table.entity or draft.unit or {"en": "unit", "fr": "unité"}}
    pack["blocks"] = {block: [c.name for c in kept if c.when == when]
                      for block, when in (("A", "before"), ("B", "policy"), ("C", "after"), ("D", ""))}
    pack["study_table"] = {"keep": [c.name for c in kept]}
    pack["privacy"]["correspondence"] = [c.name for c in table.used() if c.identifier == "direct"]
    pack["representation"] = {
        "encoder": "robust_onehot",
        **{part: [c.name for c in before if c.type == kind]
           for part, kind in (("robust", "number"), ("binary", "yes_no"), ("one_hot", "label"))}}
    pack["spaces"] = {"characteristics": {"description": "What was recorded before the policy"}}
    said = {"number": "number", "yes_no": "1 for yes, 0 for no", "label": "label normalised"}
    block_of = {"before": "A", "policy": "B", "after": "C"}
    pack["dictionary"] = [{
        "variable": c.name, "block": block_of[c.when], "source": origin[c.name],
        "transformation": said[c.type], **({"note": c.description} if c.description else {}),
        **({} if c.when == "policy" else {"measured": c.when})} for c in kept]
    equity = [c.name for c in kept if c.role == "equity_dimension"]
    if equity:
        pack["equity_dimensions"] = equity
    roles = _roles(kept)
    period = roles.get("entry_period")
    if period:
        pack["cohort"] = {"variable": period}
    pack["datasets"][table.id] = {
        "description": table.description or table.id, "shape": "unit_cross_section", "registry": True,
        "roles": roles, "measured_after": [c.name for c in kept if c.role == "outcome" and c.when == "after"]}


def _dataset(draft: Draft, table: DraftTable, pack: dict[str, Any]) -> None:
    roles = _roles(table.used())
    spec: dict[str, Any] = {"description": table.description or table.id, "shape": table.shape,
                            "source": table.id, "roles": roles}
    if table.shape in ("unit_panel", "place_panel", "time_series"):
        if table.frequency is None:
            raise DraftError(f"`{table.id}`: say how often the periods come (year, quarter, month…)")
        spec["period"] = {"frequency": table.frequency}
    if table.shape == "place_panel" or (table.entity and table.shape in ("unit_panel", "survey")):
        kind = "place" if table.shape == "place_panel" else table.entity_kind
        spec["entity"] = {"id": "place" if kind == "place" else "unit", "kind": kind, "label": table.entity}
    if table.shape in ("place_panel", "time_series"):
        if table.publication:
            spec |= {"disclosure": "public_aggregate", "publication": {"text": table.publication}}
        elif "cell_count" in roles:
            spec["disclosure"] = "derived_aggregate"
        else:
            raise DraftError(f"`{table.id}`: these figures are aggregates. Say where they were published, or "
                             "which column counts the units behind each row")
    pack["datasets"][table.id] = spec


def to_pack(draft: Draft) -> dict[str, Any]:
    """The content of `pack.yaml`."""
    pack: dict[str, Any] = {
        "schema_version": 2, "id": draft.id, "version": "1.0.0", "title": draft.title,
        "policy": draft.policy, "sources": {}, "datasets": {},
        "privacy": {"profile": "generic_minimum_cell", "min_cell": draft.min_cell}}
    register = next((t for t in draft.tables if t.shape == "register"), None)
    if any(t.shape == "linked" for t in draft.tables) and register is None:
        raise DraftError("a file is attached to a register of units, and no file is that register")
    for table in draft.tables:
        if table.shape == "contributions":
            pack["datasets"][table.id] = {
                "description": table.description or table.id, "shape": "qualitative_corpus",
                "files": [table.file], "roles": _roles(table.used()),
                "columns": {c.name: c.header for c in table.used()},
                **({"names": [draft.names]} if draft.names else {})}
            continue
        pack["sources"][table.id] = _source(table)
    if register is not None:
        _register(draft, register, pack)
    for table in draft.tables:
        if table.shape not in ("register", "linked", "contributions"):
            _dataset(draft, table, pack)
    if draft.documents:
        pack["datasets"]["documents"] = {"description": "Documents of the policy", "shape": "document_corpus",
                                         "files": list(draft.documents)}
    if not pack["datasets"]:
        raise DraftError("the study has no data yet: add a file")
    for name, declared in (("evaluation", draft.evaluation), ("economics", draft.economics)):
        if declared:
            pack[name] = declared
    return {k: v for k, v in pack.items() if v not in ({}, [])}


def write_pack(draft: Draft, folder: Path) -> Pack:
    """Write `pack.yaml` in a directory and load it back."""
    raw = to_pack(draft)
    for source in raw.get("sources", {}).values():
        try:
            validate_operations(source["transforms"])
        except (ValueError, ValidationError) as exc:
            raise DraftError(f"a preparation step is not complete: {exc}") from exc
    folder.mkdir(parents=True, exist_ok=True)
    head = "# Written by PoliSight from what an analyst declared in the browser. It can be edited by hand.\n"
    (folder / "pack.yaml").write_text(
        head + yaml.safe_dump(raw, allow_unicode=True, sort_keys=False, width=100), encoding="utf-8")
    try:
        return load_pack(folder)
    except PackError as exc:
        # Without the path of the temporary directory, which means nothing to the reader.
        raise DraftError(str(exc).split(": ", 1)[-1]) from exc


def check(draft: Draft, data_dir: Path) -> dict[str, Any]:
    """Prepare the data once in a temporary directory, and give the counts of what was done."""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        pack = write_pack(draft, root / draft.id)
        try:
            result = prepare(pack, data_dir, root / "run", root / "vault")
        except (ValueError, RuntimeError, KeyError) as exc:
            detail = f"the column {exc} is not there" if isinstance(exc, KeyError) else str(exc)
            raise DraftError(f"the data could not be prepared: {detail}") from exc
        summary = result.summary
        counts = [{"step": e.step, "source": e.source, "operation": e.operation, "message": e.message,
                   "counts": e.counts} for e in result.journal.entries]
        return {"units": summary["units"], "datasets": {
            name: {k: item[k] for k in ("shape", "rows", "places", "periods", "documents", "contributions")
                   if k in item} for name, item in summary.get("datasets", {}).items()},
            "journal": french.journal(counts), "undeclared": pack.policy.undeclared(),
            "questions": len(pack.evaluation.questions)}
