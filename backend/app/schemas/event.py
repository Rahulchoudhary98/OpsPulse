
from datetime import datetime, timezone, timedelta
from typing import Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
    field_validator,
)


class EventCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    event_id: UUID
    device_id: UUID

    event_type: str = Field(
        min_length=1,
        max_length=100,
    )

    occurred_at: datetime

    payload: dict[str, Any] = Field(
        default_factory=dict
    )

    schema_version: int = Field(
        default=1,
        ge=1,
        le=1,
    )

    @field_validator("occurred_at")
    @classmethod
    def validate_timestamp(cls, value):

        if value.tzinfo is None:
            raise ValueError(
                "Timestamp must include a timezone"
            )

        value = value.astimezone(timezone.utc)

        maximum_time = (
            datetime.now(timezone.utc)
            + timedelta(minutes=5)
        )

        if value > maximum_time:
            raise ValueError(
                "Timestamp is too far in the future"
            )

        return value


class EventBatchCreate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    events: list[dict[str, Any]] = Field(
        min_length=1,
        max_length=500,
    )


class EventIngestionResult(BaseModel):

    event_id: UUID | None = None

    status: Literal[
        "accepted",
        "duplicate",
        "rejected",
    ]

    reason: str | None = None


class EventBatchResult(BaseModel):

    total: int
    accepted: int
    duplicates: int
    rejected: int

    results: list[EventIngestionResult]


class EventResponse(BaseModel):

    event_id: UUID
    device_id: UUID
    event_type: str

    occurred_at: datetime
    received_at: datetime

    payload: dict[str, Any]
    schema_version: int
