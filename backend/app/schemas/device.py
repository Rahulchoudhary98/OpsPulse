
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class DeviceCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    device_id: UUID | None = None

    name: str = Field(
        min_length=1,
        max_length=100,
    )

    device_type: str = Field(
        min_length=1,
        max_length=50,
    )

    location: str | None = Field(
        default=None,
        max_length=500,
    )

    metadata: dict[str, Any] = Field(
        default_factory=dict
    )


class DeviceResponse(BaseModel):

    device_id: UUID
    name: str
    device_type: str
    location: str | None
    status: str

    last_seen_at: datetime | None
    last_event_at: datetime | None

    metadata: dict[str, Any]

    created_at: datetime
    updated_at: datetime
