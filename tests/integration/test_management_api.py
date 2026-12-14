
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.core.config import get_settings
from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def rule_payload():
    return {
        "name": f"Test Rule {uuid4().hex[:8]}",
        "rule_type": "threshold",
        "device_type": "integration_test_sensor",
        "severity": "critical",
        "configuration": {
            "event_type": "temperature_reading",
            "field": "temperature",
            "operator": "gt",
            "threshold": 80,
        },
        "enabled": True,
    }


@pytest.fixture
def created_rule(client, rule_payload):
    response = client.post(
        "/api/v1/rules",
        json=rule_payload,
    )

    assert response.status_code == 201
    rule = response.json()

    try:
        yield rule
    finally:
        with psycopg.connect(
            get_settings().database_url
        ) as connection:
            connection.execute(
                "DELETE FROM rules WHERE rule_id = %s",
                (rule["rule_id"],),
            )


@pytest.fixture
def created_incident(created_rule):
    device_id = uuid4()
    incident_id = uuid4()

    with psycopg.connect(
        get_settings().database_url,
        row_factory=dict_row,
    ) as connection:
        connection.execute(
            """
            INSERT INTO devices (
                device_id,
                name,
                device_type,
                status,
                last_seen_at
            )
            VALUES (
                %s, %s, %s, 'online',
                clock_timestamp()
            )
            """,
            (
                device_id,
                "Management API Test Device",
                "integration_test_sensor",
            ),
        )

        connection.execute(
            """
            INSERT INTO incidents (
                incident_id,
                device_id,
                rule_id,
                title,
                severity,
                status,
                rule_snapshot,
                evidence
            )
            VALUES (
                %s, %s, %s, %s,
                'critical', 'open', %s, %s
            )
            """,
            (
                incident_id,
                device_id,
                created_rule["rule_id"],
                "Integration Test Incident",
                Jsonb(created_rule),
                Jsonb({"reason": "Test evidence"}),
            ),
        )

    try:
        yield str(incident_id)
    finally:
        with psycopg.connect(
            get_settings().database_url
        ) as connection:
            connection.execute(
                """
                DELETE FROM notification_outbox
                WHERE incident_id IN (
                    SELECT incident_id
                    FROM incidents
                    WHERE device_id = %s
                )
                """,
                (device_id,),
            )

            connection.execute(
                """
                DELETE FROM incident_events
                WHERE incident_id IN (
                    SELECT incident_id
                    FROM incidents
                    WHERE device_id = %s
                )
                """,
                (device_id,),
            )

            connection.execute(
                "DELETE FROM incidents WHERE device_id = %s",
                (device_id,),
            )

            connection.execute(
                "DELETE FROM devices WHERE device_id = %s",
                (device_id,),
            )


def test_list_rules(client):
    response = client.get("/api/v1/rules")

    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_create_and_retrieve_rule(
    client,
    created_rule,
):
    response = client.get(
        f"/api/v1/rules/{created_rule['rule_id']}"
    )

    assert response.status_code == 200
    assert response.json()["name"] == created_rule["name"]


def test_invalid_rule_configuration(
    client,
    rule_payload,
):
    rule_payload["configuration"]["operator"] = "invalid"

    response = client.post(
        "/api/v1/rules",
        json=rule_payload,
    )

    assert response.status_code == 422


def test_update_rule(
    client,
    created_rule,
    rule_payload,
):
    rule_payload["configuration"]["threshold"] = 95

    response = client.put(
        f"/api/v1/rules/{created_rule['rule_id']}",
        json=rule_payload,
    )

    assert response.status_code == 200
    assert (
        response.json()["configuration"]["threshold"]
        == 95
    )


def test_disable_and_enable_rule(
    client,
    created_rule,
):
    url = (
        f"/api/v1/rules/"
        f"{created_rule['rule_id']}/enabled"
    )

    response = client.patch(
        url,
        json={"enabled": False},
    )

    assert response.status_code == 200
    assert response.json()["enabled"] is False

    response = client.patch(
        url,
        json={"enabled": True},
    )

    assert response.status_code == 200
    assert response.json()["enabled"] is True


def test_rule_not_found(client):
    response = client.get(
        f"/api/v1/rules/{uuid4()}"
    )

    assert response.status_code == 404


def test_list_incidents(client):
    response = client.get(
        "/api/v1/incidents",
        params={"status": "open"},
    )

    assert response.status_code == 200

    assert all(
        item["status"] == "open"
        for item in response.json()
    )


def test_get_incident(
    client,
    created_incident,
):
    response = client.get(
        f"/api/v1/incidents/{created_incident}"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "open"


def test_incident_evidence(
    client,
    created_incident,
):
    response = client.get(
        f"/api/v1/incidents/{created_incident}/evidence"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["latest_evidence"]["reason"] == "Test evidence"
    assert "rule_snapshot" in data
    assert isinstance(data["events"], list)


def test_acknowledge_incident(
    client,
    created_incident,
):
    response = client.post(
        f"/api/v1/incidents/{created_incident}/acknowledge",
        json={"operator": "test-operator"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "acknowledged"
    assert response.json()["acknowledged_at"] is not None
    assert (
        response.json()["acknowledged_by"]
        == "test-operator"
    )


def test_acknowledgement_is_idempotent(
    client,
    created_incident,
):
    url = (
        f"/api/v1/incidents/"
        f"{created_incident}/acknowledge"
    )

    first = client.post(
        url,
        json={"operator": "operator-one"},
    )

    second = client.post(
        url,
        json={"operator": "operator-two"},
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert (
        first.json()["acknowledged_at"]
        == second.json()["acknowledged_at"]
    )

    assert (
        second.json()["acknowledged_by"]
        == "operator-one"
    )


def test_resolve_incident(
    client,
    created_incident,
):
    response = client.post(
        f"/api/v1/incidents/{created_incident}/resolve",
        json={
            "operator": "test-operator",
            "resolution_note": "Issue fixed",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "resolved"
    assert response.json()["resolved_at"] is not None
    assert response.json()["resolution_note"] == "Issue fixed"


def test_resolved_incident_cannot_be_acknowledged(
    client,
    created_incident,
):
    base = f"/api/v1/incidents/{created_incident}"

    resolved = client.post(
        f"{base}/resolve",
        json={"operator": "test-operator"},
    )

    assert resolved.status_code == 200

    response = client.post(
        f"{base}/acknowledge",
        json={"operator": "test-operator"},
    )

    assert response.status_code == 409


def test_resolution_is_idempotent(
    client,
    created_incident,
):
    url = (
        f"/api/v1/incidents/"
        f"{created_incident}/resolve"
    )

    first = client.post(
        url,
        json={"operator": "operator-one"},
    )

    second = client.post(
        url,
        json={"operator": "operator-two"},
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert (
        first.json()["resolved_at"]
        == second.json()["resolved_at"]
    )

    assert (
        second.json()["resolved_by"]
        == "operator-one"
    )


def test_incident_not_found(client):
    response = client.get(
        f"/api/v1/incidents/{uuid4()}"
    )

    assert response.status_code == 404


def test_dashboard_statistics(client):
    response = client.get(
        "/api/v1/dashboard/stats"
    )

    assert response.status_code == 200

    data = response.json()

    for key in (
        "devices",
        "events",
        "incidents",
        "rules",
        "processing",
        "notifications",
    ):
        assert key in data

    devices = data["devices"]

    assert devices["total"] == (
        devices["online"]
        + devices["offline"]
        + devices["unknown"]
    )

    incidents = data["incidents"]

    assert incidents["total"] == (
        incidents["open"]
        + incidents["acknowledged"]
        + incidents["resolved"]
    )
