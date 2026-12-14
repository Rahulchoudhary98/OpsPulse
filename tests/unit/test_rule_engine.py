
from datetime import datetime, timezone, timedelta
from uuid import uuid4

import pytest

from pydantic import ValidationError

from app.schemas.rule import RuleResponse

from app.services.rule_engine import (
    evaluate_event,
    evaluate_missing_reporting,
    get_nested_value,
)


NOW = datetime.now(timezone.utc)

DEVICE_ID = uuid4()


def make_device():

    return {
        "device_id": DEVICE_ID,
        "device_type": "temperature_sensor",
        "last_seen_at": NOW,
        "created_at": NOW,
    }


def make_event(
    temperature=92.5,
    event_type="temperature_reading",
):

    return {
        "event_id": uuid4(),
        "device_id": DEVICE_ID,
        "event_type": event_type,
        "occurred_at": NOW,
        "payload": {
            "temperature": temperature,
        },
    }


def make_rule(
    rule_type="threshold",
    configuration=None,
    **kwargs,
):

    if configuration is None:

        configuration = {
            "event_type": "temperature_reading",
            "field": "temperature",
            "operator": "gt",
            "threshold": 80,
        }

    data = {
        "rule_id": uuid4(),
        "name": "Test Rule",
        "rule_type": rule_type,
        "severity": "critical",
        "configuration": configuration,
        "enabled": True,
        "created_at": NOW,
        "updated_at": NOW,
    }

    data.update(kwargs)

    return RuleResponse(**data)


@pytest.mark.parametrize(
    "comparison,actual,expected",
    [
        ("gt", 81, True),
        ("gt", 80, False),
        ("gte", 80, True),
        ("lt", 79, True),
        ("lt", 80, False),
        ("lte", 80, True),
        ("eq", 80, True),
        ("ne", 81, True),
        ("ne", 80, False),
    ],
)
def test_comparison_operators(
    comparison,
    actual,
    expected,
):

    rule = make_rule(
        configuration={
            "event_type": "temperature_reading",
            "field": "temperature",
            "operator": comparison,
            "threshold": 80,
        }
    )

    result = evaluate_event(
        rule,
        make_event(actual),
        make_device(),
    )

    assert result.matched == expected


def test_wrong_event_type():

    result = evaluate_event(
        make_rule(),
        make_event(event_type="heartbeat"),
        make_device(),
    )

    assert result.matched is False


@pytest.mark.parametrize(
    "invalid_value",
    [None, "92.5", True, [], {}],
)
def test_invalid_numeric_payload(invalid_value):

    result = evaluate_event(
        make_rule(),
        make_event(invalid_value),
        make_device(),
    )

    assert result.matched is False


def test_disabled_rule():

    result = evaluate_event(
        make_rule(enabled=False),
        make_event(),
        make_device(),
    )

    assert result.matched is False


def test_device_type_filter():

    result = evaluate_event(
        make_rule(device_type="motor"),
        make_event(),
        make_device(),
    )

    assert result.matched is False


def test_device_id_filter():

    result = evaluate_event(
        make_rule(device_id=uuid4()),
        make_event(),
        make_device(),
    )

    assert result.matched is False


def test_nested_payload():

    payload = {
        "sensor": {
            "temperature": 92.5,
        }
    }

    assert get_nested_value(
        payload,
        "sensor.temperature",
    ) == 92.5

    assert get_nested_value(
        payload,
        "sensor.humidity",
    ) is None


def test_event_type_rule():

    rule = make_rule(
        rule_type="event_type",
        configuration={
            "event_type": "motor_failure",
        },
    )

    result = evaluate_event(
        rule,
        make_event(event_type="motor_failure"),
        make_device(),
    )

    assert result.matched is True


@pytest.mark.parametrize(
    "elapsed,expected",
    [
        (30, False),
        (119, False),
        (120, True),
        (121, True),
        (300, True),
    ],
)
def test_missing_reporting(
    elapsed,
    expected,
):

    rule = make_rule(
        rule_type="missing_reporting",
        configuration={
            "timeout_seconds": 120,
        },
    )

    device = make_device()

    device["last_seen_at"] = (
        NOW - timedelta(seconds=elapsed)
    )

    result = evaluate_missing_reporting(
        rule,
        device,
        now=NOW,
    )

    assert result.matched == expected


def test_never_reported_device():

    rule = make_rule(
        rule_type="missing_reporting",
        configuration={
            "timeout_seconds": 120,
        },
    )

    device = make_device()

    device["last_seen_at"] = None

    device["created_at"] = (
        NOW - timedelta(seconds=180)
    )

    result = evaluate_missing_reporting(
        rule,
        device,
        now=NOW,
    )

    assert result.matched is True


def test_invalid_operator():

    with pytest.raises(ValidationError):

        make_rule(
            configuration={
                "event_type": "temperature_reading",
                "field": "temperature",
                "operator": "invalid",
                "threshold": 80,
            }
        )


def test_explainable_evidence():

    result = evaluate_event(
        make_rule(),
        make_event(92.5),
        make_device(),
    )

    assert result.matched is True
    assert result.details["actual_value"] == 92.5
    assert result.details["threshold"] == 80
    assert result.details["operator"] == "gt"
    assert result.reason
