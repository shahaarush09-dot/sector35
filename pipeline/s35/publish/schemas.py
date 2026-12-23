"""Everything that may appear in public data. A field missing here can't be published."""

from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from s35.provenance import Provenance

State = Literal["fresh", "stale", "failed"]
Day = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]


class Public(BaseModel):
    model_config = ConfigDict(extra="forbid")


class YieldRow(Public):
    date: Day
    term: Annotated[str, StringConstraints(pattern=r"^\d{1,2} YR$")]
    percent: Annotated[float, Field(ge=-10, le=25)]


class RuleRow(Public):
    date: Day
    title: str
    kind: Literal["Rule", "Proposed Rule"]
    agencies: list[str]
    url: Annotated[str, StringConstraints(pattern=r"^https://www\.federalregister\.gov/")]


ROW_TYPES: dict[str, type[Public]] = {
    "treasury_real_yields": YieldRow,
    "health_rules": RuleRow,
}


class SourceFile(Public):
    schema_: Literal["source/v0"] = Field("source/v0", alias="schema")
    source: str
    state: State
    as_of: Day | None
    reason: str | None
    provenance: Provenance | None
    rows: list[dict]


class SourceStatus(Public):
    id: str
    source: str
    state: State
    as_of: Day | None
    rows: int
    reason: str | None


class Manifest(Public):
    schema_: Literal["manifest/v0"] = Field("manifest/v0", alias="schema")
    run_id: str
    run_date: date
    started_at: AwareDatetime
    finished_at: AwareDatetime
    sources: list[SourceStatus]
