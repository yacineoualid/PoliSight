"""What a method receives: its datasets restricted to the roles it declared, the seed,
the minimum cell, a factory of findings, and one directory to write in."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from polisight.advisor.facts import dataset_path
from polisight.core.journal import Journal
from polisight.core.pack import Pack
from polisight.evaluation.plan import LockedPlan, PlanEntry, PlanError
from polisight.findings.model import (
    PHASE2_KINDS,
    CostBlock,
    Diagnostic,
    DocumentBlock,
    Filters,
    Finding,
    ImpactBlock,
    PlanRef,
    QualitativeBlock,
    SimulationBlock,
    StatisticBuilder,
    resolve_status,
)
from polisight.methods.spec import MethodSpec
from polisight.prep.comparison import read_comparison
from polisight.prep.datasets import period_of, to_periods

STUDY_ID = "study_id"


class MethodError(RuntimeError):
    pass


class NotReadyError(MethodError):
    """The method can run once a reviewer has decided on what it rests on."""


class FindingFactory:
    """Builds the findings of one method. Every statistic goes through the minimum cell rule."""

    def __init__(self, ctx: MethodContext) -> None:
        self._ctx = ctx
        self.findings: list[Finding] = []

    def stats(self) -> StatisticBuilder:
        number = self._ctx.first_finding_number + len(self.findings)
        return StatisticBuilder(f"F-{number:04d}", self._ctx.min_cell)

    def add(
        self,
        kind: str,
        en: str,
        fr: str,
        stats: StatisticBuilder,
        filters: Filters,
        *,
        questions: list[str] | None = None,
        subject: dict[str, Any] | None = None,
        impact: ImpactBlock | None = None,
        simulation: SimulationBlock | None = None,
        cost: CostBlock | None = None,
        document: DocumentBlock | None = None,
        qualitative: QualitativeBlock | None = None,
        diagnostics: list[Diagnostic] | None = None,
        robustness: dict[str, Any] | None = None,
        limits: list[str] | None = None,
        reason: str = "",
        role: Literal["primary", "secondary", "subgroup", "none"] = "none",
    ) -> Finding:
        spec = self._ctx.spec
        if kind not in spec.finding_kinds:
            raise MethodError(f"method {spec.id} did not declare findings of kind `{kind}`")
        if kind not in PHASE2_KINDS:
            raise MethodError("this factory builds findings of the phase 2 families")
        block = impact or simulation or cost or qualitative
        checks = diagnostics if diagnostics is not None else (block.diagnostics if block else [])
        finding = Finding(
            schema_version=2,
            id=stats.finding_id,
            study_id=self._ctx.pack.id,
            run_id=self._ctx.run_id,
            kind=kind,
            status=resolve_status(kind, filters, checks),
            functions=[],
            statement={"template": f"{kind}.v1", "text": {"en": en, "fr": fr}, "withheld": False},
            subject=subject or {},
            statistics=stats.items,
            robustness=robustness or {},
            filters=filters,
            reason=reason,
            limits=limits or [],
            disclosure=stats.disclosure(),
            provenance=self._ctx.provenance,
            family=PHASE2_KINDS[kind],
            method={"id": spec.id, "version": spec.version},
            questions=questions or [],
            plan=self._ctx.plan_ref(role),
            impact=impact,
            simulation=simulation,
            cost=cost,
            document=document,
            qualitative=qualitative,
        )
        self.findings.append(finding)
        return finding


@dataclass
class MethodContext:
    pack: Pack
    run_dir: Path
    spec: MethodSpec
    registry: dict[str, Any]  # the run registry (identity of the run)
    lock: LockedPlan | None = None
    deviation: str | None = None  # identifier of the recorded deviation, if any
    planned: bool = False  # the locked plan has an entry for this method
    first_finding_number: int = 1
    entry: PlanEntry | None = None  # what the method runs for: from the plan, else from the pack
    data_dir: Path | None = None  # only to read a comparison pool, which is never stored
    journal: Journal = field(default_factory=Journal)

    def __post_init__(self) -> None:
        self.findings = FindingFactory(self)

    @property
    def seed(self) -> int:
        return int(self.registry["seed"])

    @property
    def run_id(self) -> str:
        return str(self.registry["run_id"])

    @property
    def min_cell(self) -> int:
        return self.pack.privacy.min_cell

    @property
    def provenance(self) -> dict[str, Any]:
        return {
            "data_hash": self.registry["data_hash"],
            "pack_hash": self.registry["pack"]["hash"],
            "code_version": self.registry["code_version"],
            "seed": self.seed,
            "mode": self.registry["mode"],
        }

    @property
    def directory(self) -> Path:
        """The only directory the method writes in."""
        path = self.run_dir / "results" / self.spec.id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def plan_ref(self, role: Literal["primary", "secondary", "subgroup", "none"] = "none") -> PlanRef:
        plan_hash = self.lock.lock.hash if self.lock else None
        if self.deviation:
            return PlanRef(status="deviation", role="none", plan_hash=plan_hash, deviation=self.deviation)
        if self.lock is not None and self.planned:
            return PlanRef(status="prespecified", role=role, plan_hash=plan_hash)
        return PlanRef(status="exploratory", role="none", plan_hash=plan_hash)

    def comparison_pool(self, variables: Iterable[str]) -> pd.DataFrame:
        """Units of the declared comparison pool, read in memory. It holds later outcomes, so it
        is served only under a locked plan. Nothing of it may be written but aggregates."""
        if self.lock is None:
            raise PlanError("a comparison pool is served only under a locked analysis plan")
        table, reason = read_comparison(self.pack, self.data_dir)
        if table is None:
            raise MethodError(
                {
                    "not_declared": "the pack declares neither a treatment variable nor a comparison pool",
                    "no_data_dir": "the comparison pool is read from the data directory: pass it",
                    "file_missing": "the file of the comparison pool is not in the data directory",
                }[reason]
            )
        wanted = list(dict.fromkeys(variables))
        absent = [name for name in wanted if name not in table.columns]
        if absent:
            raise MethodError(f"the comparison pool does not provide {absent}")
        return table[wanted]

    def dataset(
        self, name: str, roles: Iterable[str], *, outcomes: Literal["all", "before"] = "all"
    ) -> pd.DataFrame:
        """Rows of a declared dataset, restricted to the variables of the roles asked for.

        A method reads only roles it declared. Outcomes measured after the start of the
        policy are served only under a locked plan; `outcomes="before"` gives the earlier
        ones, which the advisor and power calculations may read without a lock.
        """
        if name not in self.pack.datasets:
            raise MethodError(f"dataset `{name}` is not declared")
        spec = self.pack.datasets[name]
        wanted = list(dict.fromkeys(roles))
        undeclared = sorted(set(wanted) - self.spec.roles_of(spec.shape))
        if undeclared:
            raise MethodError(
                f"method {self.spec.id} did not declare the roles {undeclared} for `{spec.shape}` datasets"
            )
        absent = sorted(set(wanted) - set(spec.roles))
        if absent:
            raise MethodError(f"dataset `{name}` has no variable with the roles {absent}")
        if "outcome" in wanted and outcomes == "all" and self.lock is None:
            raise PlanError(
                "outcomes measured after the start of the policy are served only under a locked analysis plan"
            )
        columns: list[str] = []
        for role in wanted:
            columns += spec.many(role) or [str(spec.one(role))]
        path = dataset_path(self.run_dir, name, spec)
        if not path.exists():
            raise MethodError(f"dataset `{name}` was not prepared in this run")
        table = pd.read_csv(path)
        if spec.registry:
            columns = [STUDY_ID, *columns]
        table = table[columns]
        if "outcome" in wanted and outcomes == "before":
            period = spec.one("period")
            if period is None:
                return table.drop(columns=[c for c in spec.measured_after if c in table.columns])
            start = self.pack.policy.timing.start
            if start is None or spec.period is None:
                raise PlanError(
                    "the intake does not say when the policy started: outcomes before "
                    "the start cannot be told from later ones"
                )
            if "period" not in wanted:
                raise MethodError("reading earlier outcomes of a panel needs the `period` role")
            first = period_of(start, spec.period.frequency)
            keep = to_periods(table[period], spec.period.frequency).map(lambda p: p < first)
            table = table[keep.to_numpy()].reset_index(drop=True)
        return table
