"""Findings: the unit of result that PoliSight reports (docs/SPEC.md, section 5.2).

A finding is a deterministic statement backed by statistics, each with the
counts it rests on. A result becomes a validated finding only after four
filters: statistical validity, robustness, interpretability, expert review.
Rejected structures and method artefacts are kept, with their reason.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

FilterState = Literal["pass", "fail", "pending", "not_assessed", "accepted", "amended", "rejected"]
Status = Literal["candidate", "validated", "rejected", "artefact", "not_credible"]
Family = Literal["descriptive", "impact", "diagnostic", "simulation", "cost", "document", "qualitative"]
Function = Literal["allocation", "steering", "vigilance", "accountability"]
PASSING = {"pass", "accepted", "amended", "not_assessed"}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Statistic(_Model):
    id: str
    name: str
    value: float | None
    unit: str = ""
    group: str = ""
    numerator_n: int | None = None
    denominator_n: int | None = None
    suppressed: bool = False


class FilterResult(_Model):
    status: FilterState
    evidence: list[str] = []
    decided_by: str = "pipeline"


class Filters(_Model):
    statistical: FilterResult
    robustness: FilterResult
    interpretability: FilterResult
    expert: FilterResult = FilterResult(status="pending", decided_by="")


# Kinds of the exploratory analysis (docs/SPEC.md, section 5.2).
PHASE1_KINDS = ("segment_structure", "segment_profile", "exposure_asymmetry", "anomaly_profile",
                "method_artefact", "cohort_dynamic", "survival_signal", "topic", "topic_trend",
                "language_mix", "selection_contrast", "data_quality")
# Kinds added in phase 2 (docs/SPEC_PHASE2.md, section 5.1), with the family each belongs to.
PHASE2_KINDS: dict[str, str] = {
    "impact_estimate": "impact", "impact_subgroup": "impact", "design_diagnostic": "diagnostic",
    "simulation_result": "simulation", "cost_result": "cost", "document_evidence": "document",
    "qualitative_theme": "qualitative",
}
# Fields added in phase 2. They are written only when set, so that the findings of the
# exploratory analysis keep the exact content they had in phase 1.
PHASE2_FIELDS = ("family", "method", "questions", "plan", "impact", "simulation", "cost", "document",
                 "qualitative")
# Statuses that may support a recommendation, a cost analysis or a causal claim.
CITABLE = {"validated"}


class Diagnostic(_Model):
    id: str
    label: dict[str, str] = {}
    value: float | None = None
    threshold: dict[str, float] = {}
    verdict: Literal["pass", "fail", "not_applicable"]
    on_fail: Literal["not_credible", "warning"] = "not_credible"
    finding: str | None = None


class AssumptionRef(_Model):
    id: str
    label: dict[str, str] = {}
    testable: Literal["no", "partly"]
    probed_by: list[str] = []


class Uncertainty(_Model):
    interval: list[str]                 # identifiers of the two statistics that bound it
    level: float = 0.95
    standard_error: str | None = None
    inference: dict[str, Any]           # method, clusters, level of assignment
    p_value: str | None = None
    adjusted_p_value: str | None = None
    adjustment: str | None = None


class Estimand(_Model):
    name: str
    text: dict[str, str]
    population: dict[str, str]
    period: dict[str, str]
    outcome: str
    unit_of_effect: str = ""


class ImpactBlock(_Model):
    """What an effect must state to be reported at all."""

    estimand: Estimand
    design: dict[str, Any]              # id and label
    estimate: str                       # identifier of the statistic
    uncertainty: Uncertainty
    assumptions: list[AssumptionRef]
    diagnostics: list[Diagnostic]
    sensitivity: dict[str, Any] = {}
    reference_estimates: list[dict[str, Any]] = []
    minimum_detectable_effect: str | None = None
    # The interval excludes zero, and so does the p-value once corrected for multiple tests.
    detected: bool = False

    @model_validator(mode="after")
    def _complete(self) -> ImpactBlock:
        if not self.assumptions:
            raise ValueError("an impact finding states at least one assumption")
        if not self.diagnostics:
            raise ValueError("an impact finding carries at least one diagnostic")
        if len(self.uncertainty.interval) != 2:
            raise ValueError("an impact finding carries an interval with two bounds")
        if not self.design.get("id") or not self.design.get("label"):
            raise ValueError("an impact finding names its design")
        return self


class SimulationBlock(_Model):
    """What another rule would do, with nobody changing behaviour."""

    alternative: dict[str, Any]         # id, label, rule in words
    current: dict[str, str]             # the rule in force, in words
    coverage: Literal["wider", "beneficiaries"]   # whom the data cover: decides what can be answered
    population: dict[str, str]
    take_up: dict[str, Any]             # share of entitled units that take part, and where it comes from
    diagnostics: list[Diagnostic]
    assumptions: list[dict[str, str]]


class CostBlock(_Model):
    """A cost result says whose effect it uses, and every figure that was entered."""

    basis: Literal["finding", "assumption"]
    rests_on: list[str] = []            # the impact findings that give the effect
    effect: dict[str, Any]              # estimate, bounds, unit, source
    outcome: str
    perspective: Literal["public_budget", "society"]
    currency: str
    price_year: int
    base_year: int
    discount_rate: dict[str, Any]       # value and source
    horizon: list[int]
    years: list[dict[str, Any]]         # by year: cost, discounted cost, units reached, effect
    entered: list[dict[str, Any]] = []  # figures entered by hand, each with its source
    assumptions: list[dict[str, str]]
    not_valued: list[dict[str, str]] = []
    diagnostics: list[Diagnostic]

    @model_validator(mode="after")
    def _basis(self) -> CostBlock:
        if (self.basis == "finding") != bool(self.rests_on):
            raise ValueError("a cost result rests on an impact finding, or on an assumption")
        return self


class DocumentSource(_Model):
    document: str                       # D-0003
    title: str
    section: str = ""
    page: int | None = None
    last_page: int | None = None        # when the passage runs over the turn of a page
    passage: str                        # D-0003#p12
    quote: str                          # words of the document, as it writes them


class DocumentBlock(_Model):
    """What a document says, with its own words and where they stand."""

    question: str                       # as it was asked
    answer: str                         # the recorded answer it comes from
    claim: str                          # empty when the finding is given in the document's words
    language: str
    wording: Literal["model", "quotation"]
    sources: list[DocumentSource] = Field(min_length=1)
    model: str
    kept_by: str


class QualitativeBlock(_Model):
    """A theme: a code of an approved codebook, how often it was given, and how far the model's coding
    agrees with a person's. No contribution is quoted."""

    code: str
    label: dict[str, str]
    definition: str
    codebook: dict[str, Any]            # hash, who approved it, when
    coding: dict[str, Any]              # model, seed, contributions coded and not coded
    agreement: dict[str, Any]           # contributions that both coded, kappa, by language, who coded
    diagnostics: list[Diagnostic]


class PlanRef(_Model):
    status: Literal["prespecified", "exploratory", "deviation"]
    role: Literal["primary", "secondary", "subgroup", "none"] = "none"
    plan_hash: str | None = None
    deviation: str | None = None


class Finding(_Model):
    schema_version: int = 1
    id: str
    study_id: str
    run_id: str
    kind: str
    status: Status
    functions: list[Function]
    statement: dict[str, Any]
    subject: dict[str, Any] = {}
    statistics: list[Statistic] = []
    robustness: dict[str, Any] = {}
    filters: Filters
    reason: str = ""
    limits: list[str] = []
    expert_questions: list[str] = []
    disclosure: dict[str, Any] = {}
    provenance: dict[str, Any] = {}
    # Phase 2. A finding without `family` is descriptive.
    family: Family | None = None
    method: dict[str, str] | None = None
    questions: list[str] | None = None
    plan: PlanRef | None = None
    impact: ImpactBlock | None = None
    simulation: SimulationBlock | None = None
    cost: CostBlock | None = None
    document: DocumentBlock | None = None
    qualitative: QualitativeBlock | None = None

    @model_validator(mode="after")
    def _family_rules(self) -> Finding:
        expected = PHASE2_KINDS.get(self.kind)
        family = self.family or "descriptive"
        if expected is not None and family != expected:
            raise ValueError(f"a `{self.kind}` finding belongs to the `{expected}` family")
        if expected is None and family != "descriptive":
            raise ValueError(f"kind `{self.kind}` is descriptive")
        if family == "impact" and self.impact is None:
            raise ValueError("an impact finding states its estimand, design, assumptions, "
                             "diagnostics and interval")
        if family != "impact" and self.impact is not None:
            raise ValueError("only an impact finding carries an `impact` block")
        blocks = (("simulation", self.simulation), ("cost", self.cost), ("document", self.document),
                  ("qualitative", self.qualitative))
        for name, block in blocks:
            if (family == name) != (block is not None):
                raise ValueError(f"a `{name}` finding, and only it, carries a `{name}` block")
        if self.impact is not None:
            known = {s.id for s in self.statistics}
            named = [self.impact.estimate, *self.impact.uncertainty.interval]
            missing = sorted(set(named) - known)
            if missing:
                raise ValueError(f"impact figures that are not statistics of the finding: {missing}")
        if family != "descriptive" and self.schema_version < 2:
            raise ValueError("findings of phase 2 families use schema_version 2")
        if self.status == "not_credible" and family == "descriptive":
            raise ValueError("a descriptive finding that fails a filter is rejected, not `not_credible`")
        checks = self.impact or self.simulation or self.cost or self.qualitative
        failed = failed_diagnostics(checks.diagnostics) if checks is not None else []
        if self.status == "validated" and failed:
            raise ValueError("a finding with a failed diagnostic cannot be validated")
        return self

    @model_serializer(mode="wrap")
    def _phase1_shape(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        for name in PHASE2_FIELDS:
            if data.get(name) is None:
                data.pop(name, None)
        return data


def failed_diagnostics(diagnostics: list[Diagnostic]) -> list[str]:
    """Diagnostics whose failure makes a result not credible."""
    return [d.id for d in diagnostics if d.verdict == "fail" and d.on_fail == "not_credible"]


def resolve_status(kind: str, filters: Filters, diagnostics: list[Diagnostic] | None = None) -> Status:
    """Status of a result from its filters and, in phase 2, from its diagnostics.

    A method artefact is reported as such. A descriptive result that fails a filter is
    rejected. A result is validated only when the expert has accepted or amended it; until
    then it is a candidate, whatever the first three filters say.

    A result of a phase 2 family that fails a decisive diagnostic, or its statistical or
    robustness filter, is `not_credible`: kept, shown, and unable to support anything. No
    reviewer decision can validate it; a reviewer can still reject a credible result.
    """
    if kind == "method_artefact":
        return "artefact"
    if kind in PHASE2_KINDS:
        if filters.expert.status == "rejected":
            return "rejected"
        if failed_diagnostics(diagnostics or []) or "fail" in (
                filters.statistical.status, filters.robustness.status):
            return "not_credible"
    states = [filters.statistical.status, filters.robustness.status,
              filters.interpretability.status, filters.expert.status]
    if any(s in {"fail", "rejected"} for s in states):
        return "rejected"
    if filters.expert.status in {"accepted", "amended"} and all(s in PASSING for s in states[:3]):
        return "validated"
    return "candidate"


class StatisticBuilder:
    """Builds the statistics of one finding and applies the minimum cell rule.

    A statistic that rests on fewer units than the minimum cell is withheld: its value
    and its numerator are removed and it is marked as suppressed.
    """

    def __init__(self, finding_id: str, min_cell: int) -> None:
        self.finding_id = finding_id
        self.min_cell = min_cell
        self.items: list[Statistic] = []

    def add(self, name: str, value: float | None, *, unit: str = "", group: str = "",
            numerator_n: int | None = None, denominator_n: int | None = None,
            digits: int = 3) -> Statistic:
        small_numerator = numerator_n is not None and 0 < numerator_n < self.min_cell
        small_denominator = denominator_n is not None and denominator_n < self.min_cell
        # A complement under the minimum cell would reveal the same small group.
        small_complement = (numerator_n is not None and denominator_n is not None
                            and 0 < denominator_n - numerator_n < self.min_cell)
        suppressed = small_numerator or small_denominator or small_complement
        missing = value is None or value != value
        item = Statistic(
            id=f"{self.finding_id}.s{len(self.items) + 1}",
            name=name,
            value=None if suppressed or missing else round(float(value), digits),  # type: ignore[arg-type]
            unit=unit,
            group=group,
            numerator_n=None if suppressed else numerator_n,
            denominator_n=None if small_denominator else denominator_n,
            suppressed=suppressed,
        )
        self.items.append(item)
        return item

    def withhold(self, name: str, *, unit: str = "", group: str = "") -> Statistic:
        """A statistic that the disclosure gate withheld for another reason than its own size."""
        item = Statistic(id=f"{self.finding_id}.s{len(self.items) + 1}", name=name, value=None, unit=unit,
                         group=group, suppressed=True)
        self.items.append(item)
        return item

    def disclosure(self) -> dict[str, Any]:
        return {"min_cell": self.min_cell, "checked": True,
                "suppressed": [s.id for s in self.items if s.suppressed]}
