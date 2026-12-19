"""The exploratory analysis of phase 1, registered as the first method.

It wraps `analysis.pipeline.analyse` without changing it: same inputs, same files at
the same paths, same findings.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from polisight.analysis.pipeline import analyse
from polisight.core.pack import AnalysisSpec
from polisight.findings.model import PHASE1_KINDS
from polisight.methods.spec import MethodResult, MethodSpec, Requirement


class ExploratoryStructure:
    spec = MethodSpec(
        id="structure.exploratory",
        version="1.0.0",
        family="descriptive",
        title={
            "en": "Structure of the population reached: segments, atypical cases, cohorts, themes",
            "fr": "Structure de la population atteinte : segments, cas atypiques, cohortes, thèmes",
        },
        answers=frozenset({"reach_and_structure", "targeting"}),
        requires=(Requirement(shape="unit_cross_section", registry=True),),
        finding_kinds=frozenset(PHASE1_KINDS),
        needs_locked_plan=False,
        limits=("L-no-counterfactual",),
        parameters=AnalysisSpec,
    )

    def run(self, ctx: Any, params: BaseModel) -> MethodResult:
        # The settings are those of the pack (`analysis:`), as in phase 1.
        result = analyse(ctx.run_dir, ctx.pack)
        return MethodResult(summary=result.summary, wrote_findings=True)
