"""Everything that may appear in public data. A field missing here can't be published."""

from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from s35.provenance import Provenance

State = Literal["fresh", "stale", "failed", "off"]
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


Address = Annotated[str, StringConstraints(pattern=r"^[A-G][1-9]$")]
Key = Annotated[str, StringConstraints(pattern=r"^(cik:\d+|name:[a-z0-9 ]+)$")]
SecUrl = Annotated[str, StringConstraints(pattern=r"^https://(www|data)\.sec\.gov/")]
OpenUrl = Annotated[
    str,
    StringConstraints(pattern=r"^($|https://(www|data)\.sec\.gov/|https://clinicaltrials\.gov/)"),
]


class CompanyRow(Public):
    key: Key
    name: str
    ticker: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9.\-]{1,12}$")]
    other_tickers: list[str]
    exchange: str | None
    adr: bool | None
    finra_tickers: list[str]
    finra_exchange: bool
    address: Address | None
    status: Literal[
        "high", "review", "corrected", "no subsector yet", "one weak clue", "exposure only", "gone"
    ]
    # Optional, because the list may be last night's, from before this field existed.
    checked_by: Literal["Claude", "Aarush"] | None = None
    reasons: list[str]
    runner_up: str | None
    theme: str | None
    healthcare_share: Annotated[float, Field(ge=0, le=1)] | None
    filing_url: SecUrl | None
    filed: Day | None
    first_seen: Day | None
    size: Literal["over $10B", "$2B to $10B", "$300M to $2B", "under $300M"] | None
    deal_pending: bool
    deal_terms: str | None
    deal_url: SecUrl | None
    left_on: Day | None


class FigureRow(Public):
    cik: int
    metric: Literal[
        "revenue", "gross_profit", "research_and_development", "operating_income", "net_income",
        "operating_cash_flow", "capital_spending", "cash", "short_term_investments",
        "long_term_investments", "long_term_debt", "current_debt", "equity", "premiums",
        "medical_costs", "claims_payable", "shares_outstanding", "public_float",
        "shares_per_us_share",
    ]  # fmt: skip
    value: float | None
    unit: str | None
    period: str | None
    basis: Literal["last four quarters", "last full year", "balance"] | None
    worked_out: bool | None
    tag: str | None
    form: str | None
    known_at: AwareDatetime | None
    fetched_at: AwareDatetime | None
    url: SecUrl
    reason: str | None


class EventRow(Public):
    cik: int
    kind: str
    date: Day
    announced_at: AwareDatetime
    detail: str
    confirmed: bool | None
    url: SecUrl


class GapRow(Public):
    name: str
    found_in: str
    reason: str
    url: OpenUrl


class CoverageRow(Public):
    found_in: str
    expected: int
    on_list: int
    url: OpenUrl


ROW_TYPES: dict[str, type[Public]] = {
    "treasury_real_yields": YieldRow,
    "health_rules": RuleRow,
    "companies": CompanyRow,
    "figures": FigureRow,
    "events": EventRow,
    "gaps": GapRow,
    "coverage": CoverageRow,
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
    off: list[str] = []  # Providers switched off, so the site hides their widgets too
