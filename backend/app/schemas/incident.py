
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


IncidentStatus = Literal[
    "open",
    "acknowledged",
    "resolved",
]

IncidentSeverity = Literal[
    "info",
    "warning",
    "critical",
]


class IncidentResponse(BaseModel):

    incident_id: UUID
    device_id: UUID
    rule_id: UUID

    title: str
    severity: IncidentSeverity
    status: IncidentStatus

    first_detected_at: datetime
    last_detected_at: datetime

    occurrence_count: int

    rule_snapshot: dict[str, Any]
    evidence: dict[str, Any]

    acknowledged_at: datetime | None = None
    acknowledged_by: str | None = None

    resolved_at: datetime | None = None
    resolved_by: str | None = None
    resolution_note: str | None = None

    created_at: datetime
    updated_at: datetime


class IncidentAcknowledge(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    operator: str = Field(
        min_length=1,
        max_length=150,
    )


class IncidentResolve(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    operator: str = Field(
        min_length=1,
        max_length=150,
    )

    resolution_note: str | None = Field(
        default=None,
        max_length=2000,
    )


class IncidentGenerationResult(BaseModel):

    incident_id: UUID

    created: bool

    evidence_added: bool

    occurrence_count: int
