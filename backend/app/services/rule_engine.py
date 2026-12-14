
import math
import operator

from datetime import datetime, timezone
from typing import Any

from app.schemas.rule import (
    RuleResponse,
    EvaluationResult,
    ThresholdConfiguration,
    EventTypeConfiguration,
    MissingReportingConfiguration,
)


OPERATORS = {
    "gt": operator.gt,
    "gte": operator.ge,
    "lt": operator.lt,
    "lte": operator.le,
    "eq": operator.eq,
    "ne": operator.ne,
}


OPERATOR_SYMBOLS = {
    "gt": ">",
    "gte": ">=",
    "lt": "<",
    "lte": "<=",
    "eq": "==",
    "ne": "!=",
}


def get_nested_value(
    payload: dict[str, Any],
    field: str,
) -> Any:

    value = payload

    for key in field.split("."):

        if not isinstance(value, dict):
            return None

        if key not in value:
            return None

        value = value[key]

    return value


def is_numeric(value: Any) -> bool:

    if isinstance(value, bool):
        return False

    if isinstance(value, int):
        return True

    return (
        isinstance(value, float)
        and math.isfinite(value)
    )


def rule_applies_to_device(
    rule: RuleResponse,
    device: dict[str, Any],
) -> bool:

    if not rule.enabled:
        return False

    if (
        rule.device_id is not None
        and rule.device_id != device["device_id"]
    ):
        return False

    if (
        rule.device_type is not None
        and rule.device_type != device["device_type"]
    ):
        return False

    return True


def evaluate_threshold(
    rule: RuleResponse,
    event: dict[str, Any],
) -> EvaluationResult:

    config = ThresholdConfiguration.model_validate(
        rule.configuration
    )

    if event["event_type"] != config.event_type:

        return EvaluationResult(
            rule_id=rule.rule_id,
            matched=False,
            reason="Event type does not match rule",
        )

    actual_value = get_nested_value(
        event["payload"],
        config.field,
    )

    if not is_numeric(actual_value):

        return EvaluationResult(
            rule_id=rule.rule_id,
            matched=False,
            reason="Payload field is missing or non-numeric",
            details={
                "field": config.field,
            },
        )

    comparison = OPERATORS[config.operator]

    matched = comparison(
        actual_value,
        config.threshold,
    )

    symbol = OPERATOR_SYMBOLS[config.operator]

    return EvaluationResult(
        rule_id=rule.rule_id,
        matched=matched,
        reason=(
            f"{config.field}: "
            f"{actual_value} {symbol} "
            f"{config.threshold} "
            f"evaluated to {matched}"
        ),
        details={
            "rule_type": "threshold",
            "field": config.field,
            "actual_value": actual_value,
            "operator": config.operator,
            "threshold": config.threshold,
            "event_id": str(event["event_id"]),
            "event_type": event["event_type"],
        },
    )


def evaluate_event_type(
    rule: RuleResponse,
    event: dict[str, Any],
) -> EvaluationResult:

    config = EventTypeConfiguration.model_validate(
        rule.configuration
    )

    matched = (
        event["event_type"] == config.event_type
    )

    return EvaluationResult(
        rule_id=rule.rule_id,
        matched=matched,
        reason=(
            f"Received event type "
            f"'{event['event_type']}', "
            f"expected '{config.event_type}'"
        ),
        details={
            "rule_type": "event_type",
            "actual_event_type": event["event_type"],
            "expected_event_type": config.event_type,
            "event_id": str(event["event_id"]),
        },
    )


def evaluate_missing_reporting(
    rule: RuleResponse,
    device: dict[str, Any],
    now: datetime | None = None,
) -> EvaluationResult:

    if not rule_applies_to_device(rule, device):

        return EvaluationResult(
            rule_id=rule.rule_id,
            matched=False,
            reason="Rule does not apply to device",
        )

    config = MissingReportingConfiguration.model_validate(
        rule.configuration
    )

    now = now or datetime.now(timezone.utc)

    reference_time = (
        device["last_seen_at"]
        or device["created_at"]
    )

    elapsed_seconds = (
        now - reference_time
    ).total_seconds()

    matched = (
        elapsed_seconds >= config.timeout_seconds
    )

    return EvaluationResult(
        rule_id=rule.rule_id,
        matched=matched,
        reason=(
            f"Device has not reported for "
            f"{elapsed_seconds:.2f} seconds; "
            f"timeout is {config.timeout_seconds} seconds"
        ),
        details={
            "rule_type": "missing_reporting",
            "elapsed_seconds": round(
                elapsed_seconds,
                2,
            ),
            "timeout_seconds": config.timeout_seconds,
            "last_seen_at": (
                device["last_seen_at"].isoformat()
                if device["last_seen_at"]
                else None
            ),
            "reference_time": reference_time.isoformat(),
            "evaluated_at": now.isoformat(),
            "device_id": str(device["device_id"]),
        },
    )


def evaluate_event(
    rule: RuleResponse,
    event: dict[str, Any],
    device: dict[str, Any],
) -> EvaluationResult:

    if not rule_applies_to_device(rule, device):

        return EvaluationResult(
            rule_id=rule.rule_id,
            matched=False,
            reason="Rule does not apply to device",
        )

    if rule.rule_type == "threshold":

        return evaluate_threshold(
            rule,
            event,
        )

    if rule.rule_type == "event_type":

        return evaluate_event_type(
            rule,
            event,
        )

    return EvaluationResult(
        rule_id=rule.rule_id,
        matched=False,
        reason=(
            "Missing-reporting rules require "
            "periodic evaluation"
        ),
    )
