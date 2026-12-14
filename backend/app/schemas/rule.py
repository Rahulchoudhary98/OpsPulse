
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


RuleType = Literal[
    "threshold",
    "event_type",
    "missing_reporting",
]

Severity = Literal[
    "info",
    "warning",
    "critical",
]

ComparisonOperator = Literal[
    "gt",
    "gte",
    "lt",
    "lte",
    "eq",
    "ne",
]


class ThresholdConfiguration(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
        str_strip_whitespace=True,
    )

    event_type: str = Field(
        min_length=1,
        max_length=100,
    )

    field: str = Field(
        min_length=1,
        max_length=200,
    )

    operator: ComparisonOperator

    threshold: float


class EventTypeConfiguration(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    event_type: str = Field(
        min_length=1,
        max_length=100,
    )


class MissingReportingConfiguration(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    timeout_seconds: int = Field(
        ge=1,
        le=86400,
    )


CONFIGURATION_MODELS = {
    "threshold": ThresholdConfiguration,
    "event_type": EventTypeConfiguration,
    "missing_reporting": MissingReportingConfiguration,
}


class RuleCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: str = Field(
        min_length=1,
        max_length=150,
    )

    description: str | None = None

    rule_type: RuleType

    device_type: str | None = Field(
        default=None,
        max_length=50,
    )

    device_id: UUID | None = None

    severity: Severity = "warning"

    configuration: dict[str, Any]

    enabled: bool = True

    @model_validator(mode="after")
    def validate_configuration(self):

        configuration_model = (
            CONFIGURATION_MODELS[self.rule_type]
        )

        validated = configuration_model.model_validate(
            self.configuration
        )

        self.configuration = validated.model_dump()

        return self


class RuleResponse(RuleCreate):

    rule_id: UUID

    created_at: datetime
    updated_at: datetime


class EvaluationResult(BaseModel):

    rule_id: UUID

    matched: bool

    reason: str

    details: dict[str, Any] = Field(
        default_factory=dict
    )
