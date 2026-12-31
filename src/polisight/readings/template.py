"""Templates of the texts by question, and the points that a kind of policy calls for."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from polisight.core.evaluation import QuestionType
from polisight.core.policy import PolicySpec

FOLDER = Path(__file__).parent
Text = dict[str, str]
WORDED = ("brief", "observed", "next")          # a model may word them
BY_RULES = ("state", "certainty", "cannot")     # nobody but PoliSight writes them
SECTIONS = ("state", "brief", "observed", "certainty", "cannot", "next")
TITLES: dict[str, Text] = {
    "state": {"en": "Where this question stands", "fr": "Où en est cette question"},
    "brief": {"en": "Answer in brief", "fr": "Réponse en bref"},
    "observed": {"en": "What was observed", "fr": "Ce qui a été observé"},
    "certainty": {"en": "How sure we are", "fr": "Quelle confiance accorder à ce résultat"},
    "cannot": {"en": "What cannot be concluded", "fr": "Ce qui ne peut pas être conclu"},
    "next": {"en": "What to look at next", "fr": "Ce qu'il faut regarder ensuite"}}
MAX_NEXT = 2


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Cannot(_Model):
    """Sentences by method. `always` serves the methods that have none of their own."""

    always: list[Text] = []
    by_method: dict[str, list[Text]] = {}


class Template(_Model):
    id: str
    version: int
    questions: list[QuestionType]
    title: Text
    brief: str
    observed: str
    max_observed: int = Field(ge=1, le=6)
    worded: bool = True                         # whether a local model may word it
    cannot: Cannot


class Point(_Model):
    """A question for the evaluator. It says nothing of the policy under study."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,40}$")
    for_: list[str] = Field(alias="for", min_length=1)
    title: Text
    text: Text


class Changes(_Model):
    """What a study pack may change in a template. The two sections by rules are not in this list."""

    title: Text = {}
    brief: str = ""
    observed: str = ""
    leave_out: list[Literal["brief", "observed", "next"]] = []


class ReadingSpec(_Model):
    """Section `readings` of a study pack."""

    templates: dict[str, Changes] = {}
    points: list[Point] = []                    # shown before those of the kind of policy

    @model_validator(mode="after")
    def _known(self) -> ReadingSpec:
        known = {t.id for t in templates()}
        unknown = sorted((set(self.templates) | {t for p in self.points for t in p.for_}) - known)
        if unknown:
            raise ValueError(f"unknown templates: {unknown}; there are {sorted(known)}")
        ids = [p.id for p in self.points]
        if len(ids) != len(set(ids)):
            raise ValueError("each point has its own identifier")
        return self


def _yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def templates() -> tuple[Template, ...]:
    found = tuple(Template.model_validate(_yaml(p)) for p in sorted((FOLDER / "templates").glob("*.yaml")))
    served = [q for t in found for q in t.questions]
    if sorted(served) != sorted(get_args(QuestionType)):
        raise ValueError("each type of question has one template")
    return found


@lru_cache(maxsize=1)
def points_by_kind() -> dict[str, tuple[Point, ...]]:
    raw = {k: v for k, v in _yaml(FOLDER / "points.yaml").items() if k != "version"}
    kinds = set(get_args(PolicySpec.model_fields["kind"].annotation)) - {"undeclared"}
    if set(raw) != kinds | {"any"}:
        raise ValueError("points are written for each kind of policy, and for any of them")
    return {kind: tuple(Point.model_validate(p) for p in listed) for kind, listed in raw.items()}


def template_of(question_type: str, changes: dict[str, Changes] | None = None) -> Template:
    """The template of a type of question, with what the study pack changes."""
    template = next(t for t in templates() if question_type in t.questions)
    mine = (changes or {}).get(template.id)
    if mine is None:
        return template
    return template.model_copy(update={
        k: v for k, v in (("title", {**template.title, **mine.title}), ("brief", mine.brief),
                          ("observed", mine.observed)) if v})


def points_of(template: str, kind: str, spec: ReadingSpec | None = None) -> list[Point]:
    """Points that fit a template: those of the study, of the kind of policy, then of any policy. In each
    group, those that name this template first in `for` come first."""
    found: dict[str, Point] = {}
    for group in (spec.points if spec else [], points_by_kind().get(kind, ()), points_by_kind()["any"]):
        for point in sorted((p for p in group if template in p.for_), key=lambda p: p.for_.index(template)):
            found.setdefault(point.id, point)
    return list(found.values())
