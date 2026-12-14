
from datetime import datetime, timezone
from uuid import uuid4

import psycopg
import pytest

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.core.config import settings
from app.schemas.rule import RuleResponse

from app.services.rule_engine import evaluate_event

from app.services.incident_service import (
    generate_event_incident,
)


@pytest.fixture
def connection():

    conn = psycopg.connect(
        settings.database_url,
        row_factory=dict_row,
    )

    try:
        yield conn

    finally:
        conn.rollback()
        conn.close()


@pytest.fixture
def device(connection):

    return connection.execute(
        """
        INSERT INTO devices (
            name,
            device_type
        )
        VALUES (
            %s,
            'temperature_sensor'
        )
        RETURNING *
        """,
        (f"Test Sensor {uuid4()}",),
    ).fetchone()


@pytest.fixture
def rule(connection):

    configuration = {
        "event_type": "temperature_reading",
        "field": "temperature",
        "operator": "gt",
        "threshold": 80,
    }

    row = connection.execute(
        """
        INSERT INTO rules (
            name,
            rule_type,
            device_type,
            severity,
            configuration
        )
        VALUES (
            %s,
            'threshold',
            'temperature_sensor',
            'critical',
            %s
        )
        RETURNING *
        """,
        (
            f"Test Rule {uuid4()}",
            Jsonb(configuration),
        ),
    ).fetchone()

    return RuleResponse.model_validate(row)


def make_event(
    connection,
    device,
    temperature=92.5,
):

    return connection.execute(
        """
        INSERT INTO events (
            event_id,
            device_id,
            event_type,
            occurred_at,
            payload
        )
        VALUES (
            %s,
            %s,
            'temperature_reading',
            %s,
            %s
        )
        RETURNING *
        """,
        (
            uuid4(),
            device["device_id"],
            datetime.now(timezone.utc),
            Jsonb({
                "temperature": temperature,
                "unit": "C",
            }),
        ),
    ).fetchone()


def process_event(
    connection,
    rule,
    device,
    event,
):

    evaluation = evaluate_event(
        rule,
        event,
        device,
    )

    return generate_event_incident(
        connection,
        rule,
        event,
        evaluation,
    )


def test_create_incident(
    connection,
    device,
    rule,
):

    event = make_event(connection, device)

    result = process_event(
        connection,
        rule,
        device,
        event,
    )

    assert result.created is True
    assert result.evidence_added is True
    assert result.occurrence_count == 1

    incident = connection.execute(
        """
        SELECT *
        FROM incidents
        WHERE incident_id = %s
        """,
        (result.incident_id,),
    ).fetchone()

    assert incident["status"] == "open"
    assert incident["severity"] == "critical"


def test_repeated_violation(
    connection,
    device,
    rule,
):

    first = make_event(connection, device, 92.5)
    second = make_event(connection, device, 95)

    result1 = process_event(
        connection, rule, device, first
    )

    result2 = process_event(
        connection, rule, device, second
    )

    assert result1.incident_id == result2.incident_id
    assert result2.created is False
    assert result2.evidence_added is True
    assert result2.occurrence_count == 2


def test_duplicate_evidence(
    connection,
    device,
    rule,
):

    event = make_event(connection, device)

    first = process_event(
        connection, rule, device, event
    )

    second = process_event(
        connection, rule, device, event
    )

    assert first.incident_id == second.incident_id
    assert second.created is False
    assert second.evidence_added is False
    assert second.occurrence_count == 1


def test_single_notification(
    connection,
    device,
    rule,
):

    first = make_event(connection, device)
    second = make_event(connection, device, 99)

    result = process_event(
        connection, rule, device, first
    )

    process_event(
        connection, rule, device, second
    )

    count = connection.execute(
        """
        SELECT COUNT(*) AS count
        FROM notification_outbox
        WHERE incident_id = %s
        """,
        (result.incident_id,),
    ).fetchone()["count"]

    assert count == 1


def test_evidence_persistence(
    connection,
    device,
    rule,
):

    event = make_event(connection, device)

    result = process_event(
        connection, rule, device, event
    )

    evidence = connection.execute(
        """
        SELECT *
        FROM incident_events
        WHERE incident_id = %s
          AND event_id = %s
        """,
        (
            result.incident_id,
            event["event_id"],
        ),
    ).fetchone()

    assert evidence is not None

    details = evidence["evaluation_details"]

    assert details["evaluation"]["actual_value"] == 92.5
    assert details["evaluation"]["threshold"] == 80


def test_rule_snapshot(
    connection,
    device,
    rule,
):

    event = make_event(connection, device)

    result = process_event(
        connection, rule, device, event
    )

    snapshot = connection.execute(
        """
        SELECT rule_snapshot
        FROM incidents
        WHERE incident_id = %s
        """,
        (result.incident_id,),
    ).fetchone()["rule_snapshot"]

    assert snapshot["configuration"]["threshold"] == 80
    assert snapshot["configuration"]["operator"] == "gt"


def test_unmatched_rule_rejected(
    connection,
    device,
    rule,
):

    event = make_event(connection, device, 75)

    evaluation = evaluate_event(
        rule,
        event,
        device,
    )

    assert evaluation.matched is False

    with pytest.raises(ValueError):

        generate_event_incident(
            connection,
            rule,
            event,
            evaluation,
        )


def test_new_incident_after_resolution(
    connection,
    device,
    rule,
):

    first = make_event(connection, device)

    result1 = process_event(
        connection, rule, device, first
    )

    connection.execute(
        """
        UPDATE incidents
        SET
            status = 'resolved',
            resolved_at = NOW(),
            resolved_by = 'test-operator'
        WHERE incident_id = %s
        """,
        (result1.incident_id,),
    )

    second = make_event(connection, device, 96)

    result2 = process_event(
        connection, rule, device, second
    )

    assert result2.created is True
    assert result2.incident_id != result1.incident_id
    assert result2.occurrence_count == 1


def test_replay_after_resolution(
    connection,
    device,
    rule,
):

    event = make_event(connection, device)

    first = process_event(
        connection, rule, device, event
    )

    connection.execute(
        """
        UPDATE incidents
        SET
            status = 'resolved',
            resolved_at = NOW(),
            resolved_by = 'test-operator'
        WHERE incident_id = %s
        """,
        (first.incident_id,),
    )

    replay = process_event(
        connection, rule, device, event
    )

    assert replay.created is False
    assert replay.evidence_added is False
    assert replay.incident_id == first.incident_id


def test_acknowledged_incident_reused(
    connection,
    device,
    rule,
):

    first = make_event(connection, device)

    result1 = process_event(
        connection, rule, device, first
    )

    connection.execute(
        """
        UPDATE incidents
        SET
            status = 'acknowledged',
            acknowledged_at = NOW(),
            acknowledged_by = 'test-operator'
        WHERE incident_id = %s
        """,
        (result1.incident_id,),
    )

    second = make_event(connection, device, 100)

    result2 = process_event(
        connection, rule, device, second
    )

    assert result2.created is False
    assert result2.incident_id == result1.incident_id
    assert result2.occurrence_count == 2

    incident = connection.execute(
        """
        SELECT status
        FROM incidents
        WHERE incident_id = %s
        """,
        (result1.incident_id,),
    ).fetchone()

    assert incident["status"] == "acknowledged"
