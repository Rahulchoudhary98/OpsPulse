
from typing import Any

from psycopg.types.json import Jsonb

from app.schemas.rule import (
    RuleResponse,
    EvaluationResult,
)

from app.schemas.incident import (
    IncidentGenerationResult,
)


def build_rule_snapshot(
    rule: RuleResponse,
) -> dict[str, Any]:

    return rule.model_dump(mode="json")


def build_event_evidence(
    event: dict[str, Any],
    evaluation: EvaluationResult,
) -> dict[str, Any]:

    return {
        "event_id": str(event["event_id"]),
        "device_id": str(event["device_id"]),
        "event_type": event["event_type"],
        "occurred_at": event["occurred_at"].isoformat(),
        "received_at": event["received_at"].isoformat(),
        "payload": event["payload"],
        "reason": evaluation.reason,
        "evaluation": evaluation.details,
    }


def generate_event_incident(
    connection,
    rule: RuleResponse,
    event: dict[str, Any],
    evaluation: EvaluationResult,
) -> IncidentGenerationResult:

    if not evaluation.matched:
        raise ValueError(
            "Cannot generate incident for unmatched rule"
        )

    if evaluation.rule_id != rule.rule_id:
        raise ValueError(
            "Evaluation does not belong to supplied rule"
        )

    device_id = event["device_id"]
    event_id = event["event_id"]

    # Serialize incident operations for this device.
    device = connection.execute(
        """
        SELECT device_id
        FROM devices
        WHERE device_id = %s
        FOR UPDATE
        """,
        (device_id,),
    ).fetchone()

    if device is None:
        raise ValueError("Device does not exist")

    # Check whether this event has already contributed
    # to an incident for this rule, including resolved
    # incidents.
    existing_evidence = connection.execute(
        """
        SELECT
            i.incident_id,
            i.occurrence_count
        FROM incident_events AS ie
        JOIN incidents AS i
          ON i.incident_id = ie.incident_id
        WHERE ie.event_id = %s
          AND i.rule_id = %s
          AND i.device_id = %s
        LIMIT 1
        """,
        (
            event_id,
            rule.rule_id,
            device_id,
        ),
    ).fetchone()

    if existing_evidence is not None:

        return IncidentGenerationResult(
            incident_id=existing_evidence["incident_id"],
            created=False,
            evidence_added=False,
            occurrence_count=(
                existing_evidence["occurrence_count"]
            ),
        )

    evidence = build_event_evidence(
        event,
        evaluation,
    )

    rule_snapshot = build_rule_snapshot(rule)

    # Attempt to create a new active incident.
    incident = connection.execute(
        """
        INSERT INTO incidents (
            device_id,
            rule_id,
            title,
            severity,
            status,
            first_detected_at,
            last_detected_at,
            occurrence_count,
            rule_snapshot,
            evidence
        )
        VALUES (
            %s,
            %s,
            %s,
            %s,
            'open',
            clock_timestamp(),
            clock_timestamp(),
            1,
            %s,
            %s
        )
        ON CONFLICT (device_id, rule_id)
        WHERE status IN ('open', 'acknowledged')
        DO NOTHING
        RETURNING incident_id, occurrence_count
        """,
        (
            device_id,
            rule.rule_id,
            rule.name,
            rule.severity,
            Jsonb(rule_snapshot),
            Jsonb(evidence),
        ),
    ).fetchone()

    created = incident is not None

    # If creation was prevented by the unique
    # active-incident constraint, reuse that incident.
    if not created:

        incident = connection.execute(
            """
            SELECT
                incident_id,
                occurrence_count
            FROM incidents
            WHERE device_id = %s
              AND rule_id = %s
              AND status IN (
                  'open',
                  'acknowledged'
              )
            FOR UPDATE
            """,
            (
                device_id,
                rule.rule_id,
            ),
        ).fetchone()

        if incident is None:
            raise RuntimeError(
                "Active incident changed during processing"
            )

    incident_id = incident["incident_id"]

    # Evidence insertion is idempotent.
    inserted_evidence = connection.execute(
        """
        INSERT INTO incident_events (
            incident_id,
            event_id,
            evaluation_details
        )
        VALUES (%s, %s, %s)
        ON CONFLICT (incident_id, event_id)
        DO NOTHING
        RETURNING event_id
        """,
        (
            incident_id,
            event_id,
            Jsonb(evidence),
        ),
    ).fetchone()

    evidence_added = inserted_evidence is not None

    if created and not evidence_added:
        raise RuntimeError(
            "New incident has no initial evidence"
        )

    # Existing incidents are incremented only when
    # a distinct event has been attached.
    if not created and evidence_added:

        incident = connection.execute(
            """
            UPDATE incidents
            SET
                occurrence_count = occurrence_count + 1,
                last_detected_at = GREATEST(
                    last_detected_at,
                    clock_timestamp()
                ),
                evidence = %s,
                updated_at = clock_timestamp()
            WHERE incident_id = %s
            RETURNING
                incident_id,
                occurrence_count
            """,
            (
                Jsonb(evidence),
                incident_id,
            ),
        ).fetchone()

    # Generate one initial notification for each
    # newly created incident.
    if created:

        notification_payload = {
            "incident_id": str(incident_id),
            "device_id": str(device_id),
            "rule_id": str(rule.rule_id),
            "title": rule.name,
            "severity": rule.severity,
            "reason": evaluation.reason,
            "evidence": evidence,
        }

        connection.execute(
            """
            INSERT INTO notification_outbox (
                incident_id,
                notification_type,
                channel,
                payload
            )
            VALUES (
                %s,
                'incident_created',
                'simulated',
                %s
            )
            ON CONFLICT (
                incident_id,
                notification_type,
                channel
            )
            DO NOTHING
            """,
            (
                incident_id,
                Jsonb(notification_payload),
            ),
        )

    return IncidentGenerationResult(
        incident_id=incident_id,
        created=created,
        evidence_added=evidence_added,
        occurrence_count=incident["occurrence_count"],
    )
