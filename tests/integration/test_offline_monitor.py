
from datetime import datetime
from uuid import uuid4

import psycopg
import pytest

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.core.config import settings

from app.services.offline_monitor import (
    check_device_reporting,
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

    # Use PostgreSQL's clock rather than Python's
    # clock to avoid host/container clock differences.
    return connection.execute(
        """
        INSERT INTO devices (
            name,
            device_type,
            status,
            last_seen_at
        )
        VALUES (
            %s,
            %s,
            'online',
            clock_timestamp()
                - INTERVAL '300 seconds'
        )
        RETURNING *
        """,
        (
            f"Offline Test Device {uuid4()}",
            f"test-{uuid4().hex}",
        ),
    ).fetchone()


@pytest.fixture
def rule(connection, device):

    return connection.execute(
        """
        INSERT INTO rules (
            name,
            rule_type,
            device_id,
            severity,
            configuration
        )
        VALUES (
            %s,
            'missing_reporting',
            %s,
            'warning',
            %s
        )
        RETURNING *
        """,
        (
            f"Offline Test Rule {uuid4()}",
            device["device_id"],
            Jsonb({
                "timeout_seconds": 120,
            }),
        ),
    ).fetchone()


def get_incidents(
    connection,
    device,
    rule,
):

    return connection.execute(
        """
        SELECT *
        FROM incidents
        WHERE device_id = %s
          AND rule_id = %s
        ORDER BY created_at
        """,
        (
            device["device_id"],
            rule["rule_id"],
        ),
    ).fetchall()


def test_offline_detection(
    connection,
    device,
    rule,
):

    result = check_device_reporting(
        connection,
        device["device_id"],
    )

    assert result["offline"] is True

    incidents = get_incidents(
        connection,
        device,
        rule,
    )

    assert len(incidents) == 1

    assert incidents[0]["status"] == "open"


def test_device_status_updated(
    connection,
    device,
    rule,
):

    check_device_reporting(
        connection,
        device["device_id"],
    )

    row = connection.execute(
        """
        SELECT status
        FROM devices
        WHERE device_id = %s
        """,
        (device["device_id"],),
    ).fetchone()

    assert row["status"] == "offline"


def test_recently_reported_device(
    connection,
    device,
    rule,
):

    connection.execute(
        """
        UPDATE devices
        SET last_seen_at = clock_timestamp()
        WHERE device_id = %s
        """,
        (device["device_id"],),
    )

    result = check_device_reporting(
        connection,
        device["device_id"],
    )

    assert result["offline"] is False

    assert len(
        get_incidents(connection, device, rule)
    ) == 0


def test_repeated_checks_deduplicated(
    connection,
    device,
    rule,
):

    for _ in range(5):

        check_device_reporting(
            connection,
            device["device_id"],
        )

    incidents = get_incidents(
        connection,
        device,
        rule,
    )

    assert len(incidents) == 1

    assert incidents[0]["occurrence_count"] == 1


def test_single_notification(
    connection,
    device,
    rule,
):

    for _ in range(3):

        check_device_reporting(
            connection,
            device["device_id"],
        )

    incident = get_incidents(
        connection,
        device,
        rule,
    )[0]

    row = connection.execute(
        """
        SELECT COUNT(*) AS count
        FROM notification_outbox
        WHERE incident_id = %s
        """,
        (incident["incident_id"],),
    ).fetchone()

    assert row["count"] == 1


def test_offline_evidence(
    connection,
    device,
    rule,
):

    check_device_reporting(
        connection,
        device["device_id"],
    )

    incident = get_incidents(
        connection,
        device,
        rule,
    )[0]

    evidence = incident["evidence"]["evaluation"]

    assert evidence["timeout_seconds"] == 120

    reference_time = datetime.fromisoformat(
        evidence["reference_time"]
    )

    evaluated_at = datetime.fromisoformat(
        evidence["evaluated_at"]
    )

    expected_elapsed = (
        evaluated_at - reference_time
    ).total_seconds()

    assert evidence["elapsed_seconds"] >= 300

    # Verify the persisted duration is consistent
    # with the underlying evaluation timestamps.
    assert evidence["elapsed_seconds"] == pytest.approx(
        expected_elapsed,
        abs=0.01,
    )

    assert reference_time == device["last_seen_at"]


def test_never_reported_device(
    connection,
    device,
    rule,
):

    connection.execute(
        """
        UPDATE devices
        SET
            last_seen_at = NULL,
            created_at =
                clock_timestamp()
                - INTERVAL '300 seconds'
        WHERE device_id = %s
        """,
        (device["device_id"],),
    )

    result = check_device_reporting(
        connection,
        device["device_id"],
    )

    assert result["offline"] is True


def test_resolved_outage_not_reopened(
    connection,
    device,
    rule,
):

    check_device_reporting(
        connection,
        device["device_id"],
    )

    incident = get_incidents(
        connection,
        device,
        rule,
    )[0]

    connection.execute(
        """
        UPDATE incidents
        SET
            status = 'resolved',
            resolved_at = clock_timestamp(),
            resolved_by = 'test-operator'
        WHERE incident_id = %s
        """,
        (incident["incident_id"],),
    )

    check_device_reporting(
        connection,
        device["device_id"],
    )

    incidents = get_incidents(
        connection,
        device,
        rule,
    )

    assert len(incidents) == 1

    assert incidents[0]["status"] == "resolved"


def test_new_outage_after_recovery(
    connection,
    device,
    rule,
):

    check_device_reporting(
        connection,
        device["device_id"],
    )

    incident = get_incidents(
        connection,
        device,
        rule,
    )[0]

    connection.execute(
        """
        UPDATE incidents
        SET
            status = 'resolved',
            resolved_at = clock_timestamp(),
            resolved_by = 'test-operator'
        WHERE incident_id = %s
        """,
        (incident["incident_id"],),
    )

    # Simulate a new reporting period followed
    # by another outage.
    connection.execute(
        """
        UPDATE devices
        SET
            status = 'online',
            last_seen_at =
                clock_timestamp()
                - INTERVAL '180 seconds'
        WHERE device_id = %s
        """,
        (device["device_id"],),
    )

    check_device_reporting(
        connection,
        device["device_id"],
    )

    incidents = get_incidents(
        connection,
        device,
        rule,
    )

    assert len(incidents) == 2

    assert {
        row["status"]
        for row in incidents
    } == {"open", "resolved"}


def test_acknowledged_incident_reused(
    connection,
    device,
    rule,
):

    check_device_reporting(
        connection,
        device["device_id"],
    )

    incident = get_incidents(
        connection,
        device,
        rule,
    )[0]

    connection.execute(
        """
        UPDATE incidents
        SET
            status = 'acknowledged',
            acknowledged_at = clock_timestamp(),
            acknowledged_by = 'test-operator'
        WHERE incident_id = %s
        """,
        (incident["incident_id"],),
    )

    check_device_reporting(
        connection,
        device["device_id"],
    )

    incidents = get_incidents(
        connection,
        device,
        rule,
    )

    assert len(incidents) == 1

    assert incidents[0]["status"] == "acknowledged"

    assert incidents[0]["occurrence_count"] == 1
