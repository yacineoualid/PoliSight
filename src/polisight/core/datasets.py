"""Declared datasets: shape, entity, roles of variables, disclosure status.

docs/SPEC_PHASE2.md, sections 3.3 and 3.6. A dataset says what one row is and what
each variable is for; methods ask for shapes and roles, never for column names.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

Shape = Literal[
    "unit_cross_section",
    "unit_panel",
    "place_panel",
    "time_series",
    "survey",
    "event_log",
    "document_corpus",
    "qualitative_corpus",
]
Disclosure = Literal["unit_records", "derived_aggregate", "public_aggregate"]
Frequency = Literal["year", "quarter", "month", "week", "day"]

# Roles that name one variable, and roles that name a list of variables.
SINGLE_ROLES = (
    "unit_id",
    "place_id",
    "period",
    "timestamp",
    "event_type",
    "treatment",
    "treatment_received",
    "treatment_start",
    "running_variable",
    "cluster",
    "stratum",
    "weight",
    "cell_count",
    "population",
    "respondent_group",
    "contribution_id",
    "entry_period",
    "text",
    "language",
)
LIST_ROLES = ("outcome", "covariate", "cost", "equity_dimension")
ROLES = SINGLE_ROLES + LIST_ROLES

REQUIRED_ROLES: dict[str, tuple[str, ...]] = {
    "unit_cross_section": (),  # the unit identifier is the pseudonym of the study table
    "unit_panel": ("unit_id", "period"),
    "place_panel": ("place_id", "period"),
    "time_series": ("period",),
    "survey": ("unit_id", "weight"),
    "event_log": ("unit_id", "timestamp", "event_type"),
    "document_corpus": (),
    "qualitative_corpus": ("contribution_id",),
}
AGGREGATE_SHAPES = ("place_panel", "time_series")
CORPUS_SHAPES = ("document_corpus", "qualitative_corpus")
PERIOD_SHAPES = ("unit_panel", "place_panel", "time_series")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EntitySpec(_Model):
    id: str
    kind: Literal["place", "organisation", "person"]
    label: dict[str, str] = {}


class Publication(_Model):
    text: str
    document: str | None = None


class PeriodSpec(_Model):
    frequency: Frequency


class DatasetSpec(_Model):
    shape: Shape
    description: str | dict[str, str] = ""          # in one language, or in each
    entity: EntitySpec | None = None
    disclosure: Disclosure = "unit_records"
    publication: Publication | None = None
    registry: bool = False  # the unit table built by the preparation engine
    source: str | None = None  # a declared source; none for the registry and for corpora
    files: list[str] = []  # corpora: file patterns in the data directory
    # Qualitative corpora kept in tables: header of the file for each variable that has a role. Without a
    # `text` role, each file is one contribution (the transcript of an interview, for instance).
    columns: dict[str, str] = {}
    names: list[str] = []  # files with one name per line, removed from the contributions; never in a pack
    period: PeriodSpec | None = None
    roles: dict[str, str | list[str]] = {}
    measured_after: list[str] = []  # cross-sections: outcomes measured after the policy started

    @model_validator(mode="after")
    def _consistent(self) -> DatasetSpec:
        unknown = sorted(set(self.roles) - set(ROLES))
        if unknown:
            raise ValueError(f"unknown roles: {unknown}")
        for role, value in self.roles.items():
            if (role in LIST_ROLES) != isinstance(value, list):
                kind = "a list of variables" if role in LIST_ROLES else "one variable"
                raise ValueError(f"role `{role}` takes {kind}")
        missing = [role for role in REQUIRED_ROLES[self.shape] if role not in self.roles]
        if missing and not self.registry:
            raise ValueError(f"a `{self.shape}` dataset needs the roles {missing}")
        variables = self.variables()
        if len(variables) != len(set(variables)):
            raise ValueError("a variable has one role per dataset")
        if self.registry and self.shape != "unit_cross_section":
            raise ValueError("the registry dataset is a unit cross-section")
        if self.registry and (self.source or self.files):
            raise ValueError("the registry dataset is built by the preparation engine, not from `source`")
        if self.shape in CORPUS_SHAPES:
            if not self.files:
                raise ValueError("a corpus names its files with `files`")
        elif not self.registry and self.source is None:
            raise ValueError("a dataset names its `source`")
        if self.shape != "qualitative_corpus" and (self.columns or self.names or {"text", "language"} & set(
                self.roles)):
            raise ValueError("`columns`, `names` and the roles `text` and `language` are for contributions")
        if self.columns:
            unnamed = sorted(set(variables) - set(self.columns))
            if unnamed:
                raise ValueError(f"`columns` gives no header for {unnamed}")
        if "text" in self.roles and not self.columns:
            raise ValueError("a corpus with a `text` role gives the headers of its table with `columns`")
        if self.shape in PERIOD_SHAPES and self.period is None:
            raise ValueError(f"a `{self.shape}` dataset declares the frequency of its periods")
        # Disclosure (section 3.6).
        if self.disclosure == "public_aggregate" and self.publication is None:
            raise ValueError("a public aggregate cites its publication")
        if self.disclosure == "derived_aggregate" and "cell_count" not in self.roles:
            raise ValueError("a derived aggregate needs a `cell_count` role: the units behind each row")
        if self.disclosure != "unit_records" and self.shape not in AGGREGATE_SHAPES:
            raise ValueError(f"a `{self.shape}` dataset holds unit records")
        if self.shape == "place_panel":
            if self.entity is None or self.entity.kind != "place":
                raise ValueError(
                    "the rows of a place panel are places; a panel of organisations "
                    "or persons is a `unit_panel`"
                )
        if (
            self.shape in ("unit_panel", "survey", "event_log")
            and self.entity is not None
            and self.entity.kind == "place"
        ):
            raise ValueError(f"a `{self.shape}` dataset describes organisations or persons")
        outcomes = self.roles.get("outcome", [])
        stray = sorted(set(self.measured_after) - set(outcomes if isinstance(outcomes, list) else []))
        if stray:
            raise ValueError(f"`measured_after` names variables that are not outcomes: {stray}")
        return self

    def variables(self) -> list[str]:
        names: list[str] = []
        for value in self.roles.values():
            names += value if isinstance(value, list) else [value]
        return names

    def one(self, role: str) -> str | None:
        value = self.roles.get(role)
        return value if isinstance(value, str) else None

    def many(self, role: str) -> list[str]:
        value = self.roles.get(role, [])
        return list(value) if isinstance(value, list) else []

    def role_of(self, variable: str) -> str | None:
        for role, value in self.roles.items():
            if variable == value or (isinstance(value, list) and variable in value):
                return role
        return None
