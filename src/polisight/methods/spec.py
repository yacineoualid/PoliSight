"""What a method declares about itself. The declaration is data: the registry, the
advisor, the interface and the documentation read it without running anything."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from polisight.findings.model import Finding

Family = Literal["descriptive", "impact", "simulation", "cost", "document", "qualitative"]


@dataclass(frozen=True)
class Requirement:
    """A dataset the method can work on. A method may list alternatives: any one suffices."""

    shape: str
    roles: frozenset[str] = frozenset()
    optional_roles: frozenset[str] = frozenset()
    minimums: Mapping[str, int] = field(default_factory=dict)
    registry: bool = False  # needs the unit registry itself


@dataclass(frozen=True)
class Assumption:
    id: str
    text: Mapping[str, str]
    testable: Literal["no", "partly"]  # never "yes": a passed test does not prove an assumption
    probed_by: tuple[str, ...] = ()


@dataclass(frozen=True)
class DiagnosticSpec:
    id: str
    text: Mapping[str, str]
    threshold: Mapping[str, float]
    on_fail: Literal["not_credible", "warning"]
    filter: Literal["statistical", "robustness"]


class NoParameters(BaseModel):
    model_config = {"extra": "forbid"}


@dataclass(frozen=True)
class MethodSpec:
    id: str
    version: str
    family: Family
    title: Mapping[str, str]
    answers: frozenset[str]  # question types (core/evaluation.py)
    requires: tuple[Requirement, ...]
    finding_kinds: frozenset[str]
    needs_locked_plan: bool
    assignment: frozenset[str] = frozenset()
    estimand: Mapping[str, str] | None = None
    assumptions: tuple[Assumption, ...] = ()
    diagnostics: tuple[DiagnosticSpec, ...] = ()
    limits: tuple[str, ...] = ()
    parameters: type[BaseModel] = NoParameters

    def roles_of(self, shape: str) -> frozenset[str]:
        """Every role the method declared for datasets of this shape."""
        found: set[str] = set()
        for requirement in self.requires:
            if requirement.shape == shape:
                found |= requirement.roles | requirement.optional_roles
        return frozenset(found)


@dataclass
class MethodResult:
    findings: list[Finding] = field(default_factory=list)
    limits: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    # The exploratory analysis of phase 1 writes `findings.json` itself, unchanged.
    wrote_findings: bool = False


class Method(Protocol):
    spec: MethodSpec

    def run(self, ctx: Any, params: BaseModel) -> MethodResult: ...
