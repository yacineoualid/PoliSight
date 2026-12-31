"""Study pack: the declarative description of one policy and its sources.

Everything that belongs to a case (file names, sheets, column headers, mapping
tables, reference lists, validity bounds, variable blocks) lives in a pack
directory. The engine reads the pack and holds no case-specific name.

A pack carries no code. Cleaning and derivation steps are chosen from the
closed vocabulary of operations in `polisight.prep.ops`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from polisight.core.datasets import DatasetSpec
from polisight.core.economics import EconomicsSpec
from polisight.core.evaluation import EvaluationSpec
from polisight.core.migrate import upgrade_pack
from polisight.core.policy import PolicySpec
from polisight.core.registry import sha256_files
from polisight.readings.template import ReadingSpec

SCHEMA_VERSION = 2  # version 1 files are upgraded in memory (core/migrate.py)
MIN_CELL_FLOOR = 5
DECLARED = "declared.json"       # a study received for review, in place of `pack.yaml`


class PackError(ValueError):
    """The pack is invalid."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FileSpec(_Model):
    patterns: list[str] = Field(min_length=1)
    sheet: str | None = None
    # CSV files only. The defaults read what earlier versions read.
    separator: Literal[",", ";", "\t", "|"] = ","
    decimal: Literal[".", ","] = "."
    encoding: Literal["utf-8", "cp1252"] = "utf-8"


class HeaderSpec(_Model):
    mode: Literal["single", "positional"] = "single"
    skip_rows: int = 0


class ColumnSpec(_Model):
    source: str | None = None
    position: int | None = None
    role: Literal[
        "attribute", "linkage_key", "cohort", "quasi_identifier", "free_text", "equity_dimension"
    ] = "attribute"
    identifier: Literal["none", "direct", "quasi"] = "none"

    @model_validator(mode="after")
    def _one_locator(self) -> ColumnSpec:
        if (self.source is None) == (self.position is None):
            raise ValueError("a column is located by exactly one of `source` and `position`")
        return self


class HeaderMatch(_Model):
    contains: str
    case_sensitive: bool = True


class PresenceGroup(_Model):
    match: list[HeaderMatch] = Field(min_length=1)
    exclude: list[str] = []


class SourceSpec(_Model):
    description: str = ""
    file: FileSpec
    header: HeaderSpec = HeaderSpec()
    drop_unnamed_columns: bool = False
    drop_empty_rows: bool = True
    # Whitelist: a column that is not named here is never kept.
    columns: dict[str, ColumnSpec] = {}
    # Groups of columns found by header pattern. Only whether each cell is filled is
    # kept, never its content.
    presence_groups: dict[str, PresenceGroup] = {}
    transforms: list[dict[str, Any]] = []


class IndicatorSpec(_Model):
    name: str
    # The indicator is 1 when this taken column is not missing. Without it: when the key matched.
    requires: str | None = None


class LinkSpec(_Model):
    id: str
    right: str
    type: Literal["join", "membership"] = "join"
    method: Literal["exact_key", "normalised_name"]
    left_key: str
    right_key: str
    take: list[str] = []
    indicator: IndicatorSpec | None = None
    # Column whose presence defines a match in the audit. Default: the key matched.
    matched_when: str | None = None
    on_multiple_right: Literal["first", "error"] = "first"
    residual_review: bool = False


class NameProfile(_Model):
    remove_tokens: list[str] = []


class PseudonymSpec(_Model):
    prefix: str = "U"
    width: int = 4


class PrivacySpec(_Model):
    profile: str
    min_cell: int = MIN_CELL_FLOOR
    pseudonym: PseudonymSpec = PseudonymSpec()
    # Columns of the population table written to the encrypted correspondence table.
    correspondence: list[str] = []
    # Places under this population are removed from place panels (not set: no such rule).
    min_place_population: int | None = None

    @model_validator(mode="after")
    def _floor(self) -> PrivacySpec:
        if self.min_cell < MIN_CELL_FLOOR:
            raise ValueError(f"min_cell cannot be lower than {MIN_CELL_FLOOR}")
        return self


class StudyTableSpec(_Model):
    keep: list[str] = []
    rename: dict[str, str] = {}


class RepresentationSpec(_Model):
    encoder: str = "robust_onehot"
    log1p_then_robust: list[str] = []
    robust: list[str] = []
    binary: list[str] = []
    one_hot: list[str] = []
    missing: Literal["neutral_value_plus_indicator"] = "neutral_value_plus_indicator"


class RowFilter(_Model):
    column: str
    equals: int | float | str


class SpaceSpec(_Model):
    description: str = ""
    filter: RowFilter | None = None
    exclude: list[str] = []
    # Variables scaled on the rows of this space and appended to it.
    add_robust: list[str] = []


class CorpusSpec(_Model):
    text: str
    keep: list[str] = []
    strip: list[Literal["url", "email", "phone"]] = ["url", "email", "phone"]


class DictionaryEntry(_Model):
    variable: str
    block: Literal["A", "B", "C", "D"]
    source: str
    transformation: str
    note: str = ""
    # Whether the variable is measured before or after entry. Segments may split an effect only
    # when every variable that builds them is declared `before`.
    measured: Literal["before", "after"] | None = None


class AuditTarget(_Model):
    base: str
    point: str
    checkpoint: str


class VariableRef(_Model):
    variable: str
    category: str = ""


class ReplicationSpec(_Model):
    """Switches that reproduce the behaviour of the original scripts. Replication mode only."""

    # Columns kept in a space although the space excludes them (SPEC quirk P1).
    keep_in_space: dict[str, list[str]] = {}
    k: int | None = None
    audit_file: str | None = None
    audit_map: list[AuditTarget] = []
    targets: str | None = None
    package: str | None = None
    profile_map: dict[str, VariableRef] = {}
    anomaly_profile_map: dict[str, VariableRef] = {}


class SegmentationSpec(_Model):
    """Defaults are those of the thesis (§6.1); docs/METHOD.md section 15."""

    space: str | None = None  # default: the first space of the pack
    k_range: tuple[int, int] = (2, 10)
    candidates: list[int] = [3, 4, 5, 6]
    k: int | None = None  # None: the candidate with the best stability
    n_init: int = 50
    stability_resamples: int = 30
    stability_fraction: float = 0.8
    stability_n_init: int = 20
    min_stability: float = 0.8
    gmm_n_init: int = 10
    pca_variance: float = 0.8
    borderline_probability: float = 0.6
    # Above this number of units, quadratic methods work on a documented subsample.
    max_units_quadratic: int = 20000


class ExtraAnomalySpace(_Model):
    lof_neighbors: int = 20


class AnomalySpec(_Model):
    """Defaults are those of the thesis (§6.2.1)."""

    min_samples: int = 8
    contamination: float = 0.05
    sensitivity: list[float] = [0.03, 0.05, 0.08]
    n_estimators: int = 300
    lof_neighbors: int = 20
    concordance: int = 2
    # A detector that flags more than this share of a segment is reported as an artefact.
    artefact_share: float = 0.25
    # Spaces searched as a whole, without a split by segment.
    extra_spaces: dict[str, ExtraAnomalySpace] = {}
    profile: list[str] = []


class TopicSpec(_Model):
    """Defaults are those of the thesis (§6.2.6)."""

    n_topics: int = 7
    min_df: int = 8
    max_df: float = 0.4
    ngram_max: int = 2
    max_iter: int = 60
    top_terms: int = 10
    language: str = "fr"
    stopwords: str | None = None
    official_nomenclature: str | None = None


class ProjectionSpec(_Model):
    umap_neighbors: int = 30
    umap_min_dist: float = 0.15


class AnalysisSpec(_Model):
    segmentation: SegmentationSpec = SegmentationSpec()
    anomalies: AnomalySpec = AnomalySpec()
    topics: TopicSpec = TopicSpec()
    projection: ProjectionSpec = ProjectionSpec()
    # Binary variables whose rate by segment is reported as exposure to an instrument.
    instruments: list[str] = []
    survival_signal: str | None = None


class CohortSpec(_Model):
    variable: str
    partial: list[int] = []
    term_years: int | None = None


class LLMSpec(_Model):
    """Vocabulary of the case that the wording rules of the language layer need."""

    # Words that name the policy and its instruments, by language (causal-wording linter).
    policy_terms: dict[str, list[str]] = {}
    # Nouns that designate units, by language (a count under the minimum cell is refused).
    unit_nouns: dict[str, list[str]] = {}


class OutcomeSpec(_Model):
    """An outcome measured after entry (`post`) and, for a before-after contrast, before it (`pre`)."""

    id: str
    post: str
    pre: str | None = None
    label: dict[str, str] = {}


class MatchingSpec(_Model):
    exact: list[str] = []
    binned: dict[str, int] = {}  # numeric covariate -> number of quantile bins
    within_entry_period: bool = True
    min_group: int = 20  # fewer matched participants than this: no estimate for the group


class ComparisonSpec(_Model):
    """Units that applied and did not enter the programme. Read on request, never stored."""

    label: dict[str, str]
    source: SourceSpec
    entry: str  # column of the comparison table that holds the entry period


class ReviewSpec(_Model):
    impact_signatures: int = Field(default=1, ge=1, le=3)  # reviewers who must accept an effect


class CounterfactualSpec(_Model):
    """Materials of a later impact evaluation (separate module; never part of the findings)."""

    comparison: ComparisonSpec | None = None
    covariates: list[str] = []  # measured before entry, present for both groups
    outcomes: list[OutcomeSpec] = []
    matching: MatchingSpec = MatchingSpec()

    @model_validator(mode="after")
    def _no_identifier(self) -> CounterfactualSpec:
        if self.comparison is not None:
            direct = [name for name, column in self.comparison.source.columns.items()
                      if column.identifier == "direct"]
            if direct:
                raise ValueError(f"the comparison source must not read direct identifiers: {direct}")
        unknown = sorted((set(self.matching.exact) | set(self.matching.binned)) - set(self.covariates))
        if unknown:
            raise ValueError(f"matching variables that are not declared covariates: {unknown}")
        return self


class Pack(_Model):
    schema_version: int
    id: str
    version: str
    title: dict[str, str]
    unit: dict[str, Any] = {}
    policy_context: dict[str, Any] = {}
    policy: PolicySpec = PolicySpec()
    # Source of the unit registry. Empty: the study has no list of units (phase 2).
    population: str = ""
    sources: dict[str, SourceSpec] = {}
    datasets: dict[str, DatasetSpec] = {}
    evaluation: EvaluationSpec = EvaluationSpec()
    designs: list[dict[str, Any]] = []
    advisor: dict[str, Any] = {}          # `thresholds`: overrides of the advisor's conventions
    name_profiles: dict[str, NameProfile] = {}
    linkage: list[LinkSpec] = []
    features: list[dict[str, Any]] = []
    blocks: dict[Literal["A", "B", "C", "D"], list[str]] = {}
    cohort: CohortSpec | None = None
    equity_dimensions: list[str] = []
    study_table: StudyTableSpec = StudyTableSpec()
    privacy: PrivacySpec
    representation: RepresentationSpec = RepresentationSpec()
    spaces: dict[str, SpaceSpec] = {}
    corpus: CorpusSpec | None = None
    dictionary: list[DictionaryEntry] = []
    seed: int = 42
    analysis: AnalysisSpec = AnalysisSpec()
    replication: ReplicationSpec | None = None
    llm: LLMSpec = LLMSpec()
    counterfactual: CounterfactualSpec = CounterfactualSpec()
    economics: EconomicsSpec = EconomicsSpec()
    review: ReviewSpec = ReviewSpec()
    readings: ReadingSpec = ReadingSpec()

    # Set by `load_pack`.
    root: Path = Field(default=Path("."), exclude=True)
    content_hash: str = Field(default="", exclude=True)
    file_schema_version: int = Field(default=SCHEMA_VERSION, exclude=True)
    # A study received for review: its declarations alone, without a source nor a dataset
    # (`polisight.exchange`). Nothing can be run on it.
    received: bool = Field(default=False, exclude=True)

    @model_validator(mode="before")
    @classmethod
    def _upgrade(cls, raw: Any) -> Any:
        if isinstance(raw, dict) and "file_schema_version" not in raw:
            version = raw.get("schema_version")
            raw = upgrade_pack(raw)
            raw["file_schema_version"] = version
        return raw

    @property
    def has_registry(self) -> bool:
        return bool(self.population)

    def registry_dataset(self) -> str | None:
        return next((name for name, spec in self.datasets.items() if spec.registry), None)

    @model_validator(mode="after")
    def _consistent(self) -> Pack:
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f"unsupported schema_version {self.schema_version}")
        if self.received:
            return self                     # nothing to check against: there are no data
        valued = {o.outcome for o in self.economics.outcomes}
        unknown = sorted(valued - {i.id for i in self.evaluation.indicators})
        if unknown:
            raise ValueError(f"`economics.outcomes` names undeclared indicators: {unknown}")
        if self.has_registry:
            if self.population not in self.sources:
                raise ValueError(f"population source `{self.population}` is not declared")
            absent = [name for name, value in (("unit", self.unit), ("blocks", self.blocks),
                                               ("study_table", self.study_table.keep),
                                               ("spaces", self.spaces)) if not value]
            if absent:
                raise ValueError(f"a study with a unit registry declares {absent}")
        else:
            unused = [name for name, value in (("blocks", self.blocks), ("spaces", self.spaces),
                                               ("study_table", self.study_table.keep),
                                               ("linkage", self.linkage), ("features", self.features),
                                               ("corpus", self.corpus)) if value]
            if unused:
                raise ValueError(f"sections {unused} need a unit registry (`population`)")
            if not self.datasets:
                raise ValueError("a study declares a unit registry (`population`) or at least one dataset")
        registries = [name for name, spec in self.datasets.items() if spec.registry]
        if len(registries) != (1 if self.has_registry else 0):
            raise ValueError("exactly one dataset is the unit registry when `population` is set")
        kept_names = {self.study_table.rename.get(name, name) for name in self.study_table.keep}
        for name, spec in self.datasets.items():
            if spec.source is not None and spec.source not in self.sources:
                raise ValueError(f"dataset `{name}`: source `{spec.source}` is not declared")
            if spec.registry:
                stray = sorted(set(spec.variables()) - kept_names)
                if stray:
                    raise ValueError(f"dataset `{name}`: roles on variables that the study table "
                                     f"does not keep: {stray}")
        for indicator in self.evaluation.indicators:
            if indicator.dataset not in self.datasets:
                raise ValueError(f"indicator {indicator.id}: dataset `{indicator.dataset}` is not declared")
            spec = self.datasets[indicator.dataset]
            known = kept_names if spec.registry else set(spec.variables())
            if indicator.variable not in known:
                raise ValueError(f"indicator {indicator.id}: `{indicator.variable}` has no role in "
                                 f"dataset `{indicator.dataset}`")
        for link in self.linkage:
            if link.right not in self.sources:
                raise ValueError(f"link `{link.id}`: source `{link.right}` is not declared")
        ids = [link.id for link in self.linkage]
        if len(ids) != len(set(ids)):
            raise ValueError("link identifiers must be unique")
        encoded = (
            self.representation.log1p_then_robust
            + self.representation.robust
            + self.representation.binary
            + self.representation.one_hot
        )
        if len(encoded) != len(set(encoded)):
            raise ValueError("a variable is encoded twice in `representation`")
        documented = {entry.variable for entry in self.dictionary}
        extra = [name for space in self.spaces.values() for name in space.add_robust]
        missing = sorted(set(encoded + extra) - documented)
        if missing:
            raise ValueError(f"variables without a dictionary entry: {missing}")
        kept = {self.study_table.rename.get(name, name) for name in self.study_table.keep}
        needed = set(self.counterfactual.covariates)
        for outcome in self.counterfactual.outcomes:
            needed |= {outcome.post} | ({outcome.pre} if outcome.pre else set())
        absent = sorted(needed - kept)
        if absent:
            raise ValueError(f"counterfactual variables that the study table does not keep: {absent}")
        return self

    def resolve(self, relative: str) -> Path:
        """Path of a file named in the pack. It must stay inside the pack or its repository."""
        return (self.root / relative).resolve()


def _received(path: Path) -> Pack:
    """The declarations of a study that somebody else analysed (`polisight.exchange.declared`)."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        pack = Pack.model_validate({**raw["declared"], "received": True})
    except (ValueError, AttributeError, TypeError, KeyError) as exc:
        raise PackError(f"invalid declarations {path}: {exc}") from exc
    pack.root, pack.content_hash = path.parent.resolve(), str(raw.get("pack_hash", ""))
    return pack


def load_pack(path: str | Path) -> Pack:
    """Load and validate a pack from its directory (or from its `pack.yaml`)."""
    root = Path(path)
    if root.is_file():
        root = root.parent
    manifest = root / "pack.yaml"
    if not manifest.is_file():
        if (root / DECLARED).is_file():
            return _received(root / DECLARED)
        raise PackError(f"no pack.yaml in {root}")
    try:
        with manifest.open(encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" (line {mark.line + 1})" if mark is not None else ""
        raise PackError(f"{manifest} is not valid YAML{where}") from exc
    if isinstance(raw, dict) and "received" in raw:
        raise PackError(f"invalid pack {manifest}: `received` is not declared")
    try:
        pack = Pack.model_validate(raw)
    except (ValueError, AttributeError, TypeError) as exc:
        raise PackError(f"invalid pack {manifest}: {exc}") from exc
    pack.root = root.resolve()
    files = [p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    pack.content_hash = sha256_files(files, root)
    return pack
