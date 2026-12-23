"""Where a figure came from, and when the world could first have known it."""

from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, model_validator


class Provenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source: str
    source_url: str
    period: str
    known_at: AwareDatetime
    fetched_at: AwareDatetime

    @model_validator(mode="after")
    def _known_before_fetched(self) -> Self:
        if self.known_at > self.fetched_at:
            raise ValueError("known_at is after fetched_at")
        return self
