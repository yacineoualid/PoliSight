"""Registry of methods: built-in ones and plug-ins.

A plug-in is an installed Python distribution that exposes a method under the
entry-point group `polisight.methods`. It is code that the administrator chose to
install; PoliSight does not sandbox it. What the engine guarantees is narrower: a
method reaches data only through its context, writes only in its own directory, and
its findings pass through the same gate as every other.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from importlib import metadata
from typing import Any

from polisight.core.datasets import REQUIRED_ROLES, ROLES
from polisight.core.evaluation import QuestionType
from polisight.core.pack import Pack
from polisight.findings.model import PHASE1_KINDS, PHASE2_KINDS
from polisight.methods.spec import Method, MethodSpec

ENTRY_POINT_GROUP = "polisight.methods"
_ID = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
_QUESTION_TYPES = set(QuestionType.__args__)  # type: ignore[attr-defined]
# The finding family that each method family produces besides diagnostics.
_FAMILY_OF_KIND = {**dict.fromkeys(PHASE1_KINDS, "descriptive"), **PHASE2_KINDS}


class RegistryError(ValueError):
    pass


def check_spec(spec: MethodSpec) -> None:
    """Refuse a declaration that is incomplete or inconsistent."""
    if not _ID.match(spec.id):
        raise RegistryError(f"method identifier `{spec.id}` is not of the form `family.name`")
    if not spec.title.get("en"):
        raise RegistryError(f"{spec.id}: a method has an English title")
    unknown = sorted(set(spec.answers) - _QUESTION_TYPES)
    if unknown or not spec.answers:
        raise RegistryError(f"{spec.id}: question types {unknown or 'missing'}")
    if not spec.requires:
        raise RegistryError(f"{spec.id}: a method declares the data it needs")
    for requirement in spec.requires:
        if requirement.shape not in REQUIRED_ROLES:
            raise RegistryError(f"{spec.id}: unknown dataset shape `{requirement.shape}`")
        stray = sorted((requirement.roles | requirement.optional_roles) - set(ROLES))
        if stray:
            raise RegistryError(f"{spec.id}: unknown roles {stray}")
    stray_kinds = sorted(set(spec.finding_kinds) - set(_FAMILY_OF_KIND))
    if stray_kinds or not spec.finding_kinds:
        raise RegistryError(
            f"{spec.id}: finding kinds outside the closed list: {stray_kinds or 'none declared'}"
        )
    families = {_FAMILY_OF_KIND[kind] for kind in spec.finding_kinds} - {"diagnostic"}
    if families - {spec.family}:
        raise RegistryError(
            f"{spec.id}: a `{spec.family}` method cannot produce findings of "
            f"{sorted(families - {spec.family})}"
        )
    diagnostic_ids = [d.id for d in spec.diagnostics]
    if len(diagnostic_ids) != len(set(diagnostic_ids)):
        raise RegistryError(f"{spec.id}: diagnostic identifiers must be unique")
    for assumption in spec.assumptions:
        if assumption.testable not in ("no", "partly"):
            raise RegistryError(f"{spec.id}: an assumption is testable `no` or `partly`")
        missing = sorted(set(assumption.probed_by) - set(diagnostic_ids))
        if missing:
            raise RegistryError(f"{spec.id}: assumption {assumption.id} names undeclared diagnostics")
    if spec.family == "impact":
        if not spec.estimand or not spec.assumptions or not spec.diagnostics:
            raise RegistryError(
                f"{spec.id}: an impact method declares its estimand, its assumptions and its diagnostics"
            )
        if not spec.needs_locked_plan:
            raise RegistryError(f"{spec.id}: an impact method runs under a locked plan")
    if spec.family in ("simulation", "cost") and not spec.needs_locked_plan:
        raise RegistryError(f"{spec.id}: a `{spec.family}` method runs under a locked plan")


class Registry:
    def __init__(self) -> None:
        self._methods: dict[str, Method] = {}
        self._provider: dict[str, str] = {}

    def register(self, method: Method, provider: str = "polisight") -> None:
        spec = getattr(method, "spec", None)
        if not isinstance(spec, MethodSpec) or not callable(getattr(method, "run", None)):
            raise RegistryError("a method has a `spec` and a `run`")
        check_spec(spec)
        if spec.id in self._methods:
            raise RegistryError(f"method `{spec.id}` is already registered by {self._provider[spec.id]}")
        self._methods[spec.id] = method
        self._provider[spec.id] = provider

    def __contains__(self, method_id: object) -> bool:
        return method_id in self._methods

    def __iter__(self) -> Iterator[str]:
        return iter(sorted(self._methods))

    def get(self, method_id: str) -> Method:
        if method_id not in self._methods:
            raise RegistryError(f"no method `{method_id}` is registered")
        return self._methods[method_id]

    def provider(self, method_id: str) -> str:
        return self._provider[method_id]

    def specs(self) -> list[MethodSpec]:
        return [self._methods[name].spec for name in self]


def builtin_methods() -> list[Method]:
    from polisight.economics.analysis import CostBenefit, CostEffectiveness
    from polisight.impact.did import DifferenceInDifferences
    from polisight.impact.discontinuity import Discontinuity
    from polisight.impact.experiment import Experiment
    from polisight.impact.interrupted import InterruptedSeries
    from polisight.impact.matching import Matching
    from polisight.impact.staggered import Staggered
    from polisight.impact.synthetic_control import SyntheticControl
    from polisight.library.method import Documents
    from polisight.methods.exploratory import ExploratoryStructure
    from polisight.qualitative.method import Themes
    from polisight.simulation.rule_change import RuleChange

    return [ExploratoryStructure(), Experiment(), Matching(), DifferenceInDifferences(), Staggered(),
            SyntheticControl(), InterruptedSeries(), RuleChange(), CostEffectiveness(), CostBenefit(),
            Discontinuity(), Documents(), Themes()]


def load_registry(entry_points: Any = None) -> Registry:
    """Built-in methods, then plug-ins. A plug-in that cannot be registered is an error."""
    registry = Registry()
    for method in builtin_methods():
        registry.register(method)
    found = metadata.entry_points(group=ENTRY_POINT_GROUP) if entry_points is None else entry_points
    for point in sorted(found, key=lambda p: p.name):
        try:
            loaded = point.load()
            method = loaded() if isinstance(loaded, type) else loaded
        except Exception as exc:  # whatever the code of a plug-in raises when it is read
            raise RegistryError(f"the plug-in `{point.name}` cannot be loaded: {type(exc).__name__}: {exc}"
                                ) from exc
        distribution = getattr(getattr(point, "dist", None), "name", None) or point.name
        registry.register(method, provider=str(distribution))
    return registry


def applicable(spec: MethodSpec, pack: Pack) -> tuple[bool, str, list[str]]:
    """Whether the pack declares data the method can work on.

    This looks at shapes and roles only. Whether a design is defensible for the policy
    is the design advisor's question. Returns (yes or no, reason, usable datasets).
    """
    usable = []
    for name, dataset in pack.datasets.items():
        for requirement in spec.requires:
            if (
                dataset.shape == requirement.shape
                and requirement.roles <= set(dataset.roles)
                and (dataset.registry or not requirement.registry)
            ):
                usable.append(name)
                break
    if usable:
        return True, "", usable
    needs = " or ".join(
        ("the unit registry" if r.registry else f"a `{r.shape}` dataset")
        + (f" with roles {sorted(r.roles)}" if r.roles else "")
        for r in spec.requires
    )
    return False, f"needs {needs}; the pack declares none", []
