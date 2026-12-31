"""Evaluation framework declared in a pack: theory of change, questions, indicators.

docs/SPEC_PHASE2.md, section 6. The evaluation matrix is derived from these
(`polisight.evaluation.matrix`), never typed a second time.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

Criterion = Literal["relevance", "coherence", "effectiveness", "efficiency", "impact", "sustainability"]
QuestionType = Literal[
    "reach_and_structure",
    "targeting",
    "consistency_with_rules",
    "implementation",
    "effect_on_outcome",
    "effect_heterogeneity",
    "rule_change",
    "value_for_money",
    "perception_and_experience",
    "persistence",
    "mechanism",
]
# What a type of question asks of the theory of change, and not of a method (docs/SPEC_PHASE4.md, section 5).
MECHANISM = "mechanism"
CRITERIA: tuple[str, ...] = (
    "relevance",
    "coherence",
    "effectiveness",
    "efficiency",
    "impact",
    "sustainability",
)
LEVELS = ("input", "activity", "output", "outcome", "impact")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Node(_Model):
    id: str
    level: Literal["input", "activity", "output", "outcome", "impact"]
    text: dict[str, str]
    indicator: str | None = None


class Link(_Model):
    source: str
    target: str
    assumption: dict[str, str] = {}


class Factor(BaseModel):
    """Something other than the policy that could explain what is observed."""

    model_config = ConfigDict(extra="allow")        # the list was free before it received evidence
    id: str = ""                    # F1, F2… in the order of the list when it is not given
    text: dict[str, str] = {}


def link_id(link: Link) -> str:
    return f"{link.source}>{link.target}"


class TheoryOfChange(_Model):
    nodes: list[Node] = []
    links: list[Link] = []
    external_factors: list[Factor] = []

    @model_validator(mode="after")
    def _graph(self) -> TheoryOfChange:
        level = {node.id: LEVELS.index(node.level) for node in self.nodes}
        if len(level) != len(self.nodes):
            raise ValueError("node identifiers must be unique")
        for link in self.links:
            if link.source not in level or link.target not in level:
                raise ValueError(f"link {link.source} -> {link.target} names an undeclared node")
            if level[link.target] < level[link.source]:
                raise ValueError(f"link {link.source} -> {link.target} goes back a level")
        if len({link_id(link) for link in self.links}) != len(self.links):
            raise ValueError("a link of the theory of change is declared once")
        for number, factor in enumerate(self.external_factors, start=1):
            factor.id = factor.id or f"F{number}"
        if len({factor.id for factor in self.external_factors}) != len(self.external_factors):
            raise ValueError("the factors outside the policy have identifiers of their own")
        # Links inside one level could still form a cycle.
        after: dict[str, set[str]] = {node: set() for node in level}
        for link in self.links:
            after[link.source].add(link.target)
        state: dict[str, int] = {}

        def visit(node: str) -> None:
            if state.get(node) == 1:
                raise ValueError("the theory of change contains a cycle")
            if state.get(node) == 2:
                return
            state[node] = 1
            for target in sorted(after[node]):
                visit(target)
            state[node] = 2

        for node in sorted(level):
            visit(node)
        return self


class Indicator(_Model):
    id: str
    label: dict[str, str] = {}
    dataset: str
    variable: str
    unit: str = ""
    unit_label: dict[str, str] = {}  # the unit in words, by language
    direction: Literal["increase", "decrease", "none"] = "none"


class Subgroup(_Model):
    by: str


class Question(_Model):
    id: str
    criterion: Criterion
    type: QuestionType
    text: dict[str, str]
    nodes: list[str] = []
    primary_outcome: str | None = None
    secondary_outcomes: list[str] = []
    subgroups: list[Subgroup] = []


class EvaluationSpec(_Model):
    theory_of_change: TheoryOfChange = TheoryOfChange()
    indicators: list[Indicator] = []
    questions: list[Question] = []

    @model_validator(mode="after")
    def _references(self) -> EvaluationSpec:
        indicators = [i.id for i in self.indicators]
        questions = [q.id for q in self.questions]
        for ids, what in ((indicators, "indicator"), (questions, "question")):
            if len(ids) != len(set(ids)):
                raise ValueError(f"{what} identifiers must be unique")
        nodes = {node.id for node in self.theory_of_change.nodes}
        for node in self.theory_of_change.nodes:
            if node.indicator and node.indicator not in indicators:
                raise ValueError(f"node {node.id} names an undeclared indicator")
        for question in self.questions:
            named = [question.primary_outcome, *question.secondary_outcomes]
            unknown = sorted({i for i in named if i} - set(indicators))
            if unknown:
                raise ValueError(f"question {question.id} names undeclared indicators: {unknown}")
            if question.primary_outcome in question.secondary_outcomes:
                raise ValueError(f"question {question.id}: the primary outcome is also secondary")
            stray = sorted(set(question.nodes) - nodes)
            if stray:
                raise ValueError(f"question {question.id} names undeclared nodes: {stray}")
        return self

    def indicator(self, indicator_id: str) -> Indicator:
        return next(i for i in self.indicators if i.id == indicator_id)
