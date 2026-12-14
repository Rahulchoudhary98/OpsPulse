
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from app.core.database import get_connection
from app.core.logging import get_logger

from app.schemas.rule import (
    RuleResponse,
    EvaluationResult,
)

from app.services.rule_engine import (
    evaluate_missing_reporting,
)

from app.services.incident_service import (
    build_rule_snapshot,
)


logger = get_logger("offline_monitor")


def generate_offline_incident(
    connection,
    rule: RuleResponse,
    device: dict[str, Any],
    evaluation: EvaluationResult,
) -> bool:

    if rule.rule_type != "missing_reporting":
        raise ValueError("Expected missing-reporting rule")

    if not evaluation.matched:
        raise ValueError("Rule did not match")

    if evaluation.rule_id != rule.rule_id:
        raise ValueError("Evaluation rule mismatch")

    device_id = device["device_id"]

    evidence = {
        "device_id": str(device_id),
        "device_name": device["name"],
        "reason": evaluation.reason,
        "evaluation": evaluation.details,
    }

    # Avoid reopening an incident that an operator
    # resolved during the same continuous outage.
    previous = connection.execute(
        """
        SELECT incident_id, evidence
        FROM incidents
        WHERE device_id = %s
          AND rule_id = %s
          AND status = 'resolved'
        ORDER BY resolved_at DESC
        LIMIT 1
        """,
        (device_id, rule.rule_id),
    ).fetchone()

    if previous is not None:

        previous_reference = (
            previous["evidence"]
            .get("evaluation", {})
            .get("reference_time")
        )

        current_reference = (
            evaluation.details.get("reference_time")
        )

        if (
            current_reference is not None
            and previous_reference == current_reference
        ):
            return False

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
        RETURNING incident_id
        """,
        (
            device_id,
            rule.rule_id,
            rule.name,
            rule.severity,
            Jsonb(build_rule_snapshot(rule)),
            Jsonb(evidence),
        ),
    ).fetchone()

    if incident is None:

        # Update evidence without increasing the
        # occurrence count on every monitoring check.
        connection.execute(
            """
            UPDATE incidents
            SET
                last_detected_at = GREATEST(
                    last_detected_at,
                    clock_timestamp()
                ),
                evidence = %s,
                updated_at = clock_timestamp()
            WHERE device_id = %s
              AND rule_id = %s
              AND status IN (
                  'open',
                  'acknowledged'
              )
            """,
            (
                Jsonb(evidence),
                device_id,
                rule.rule_id,
            ),
        )

        return False

    incident_id = incident["incident_id"]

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

    return True


def check_device_reporting(
    connection,
    device_id: UUID,
) -> dict[str, Any]:

    # Lock and re-read the current device state.
    # Ingestion uses the same device row lock.
    device = connection.execute(
        """
        SELECT *
        FROM devices
        WHERE device_id = %s
        FOR UPDATE
        """,
        (device_id,),
    ).fetchone()

    if device is None:
        return {
            "checked": False,
            "offline": False,
            "created_incidents": 0,
        }

    rule_rows = connection.execute(
        """
        SELECT *
        FROM rules
        WHERE enabled = TRUE
          AND rule_type = 'missing_reporting'
          AND (
              device_id IS NULL
              OR device_id = %s
          )
          AND (
              device_type IS NULL
              OR device_type = %s
          )
        ORDER BY rule_id
        """,
        (
            device_id,
            device["device_type"],
        ),
    ).fetchall()

    current_time = connection.execute(
        """
        SELECT clock_timestamp() AS current_time
        """
    ).fetchone()["current_time"]

    offline = False
    created_incidents = 0

    for row in rule_rows:

        rule = RuleResponse.model_validate(row)

        evaluation = evaluate_missing_reporting(
            rule,
            device,
            now=current_time,
        )

        if not evaluation.matched:
            continue

        offline = True

        created = generate_offline_incident(
            connection,
            rule,
            device,
            evaluation,
        )

        if created:
            created_incidents += 1

    if offline:

        connection.execute(
            """
            UPDATE devices
            SET
                status = 'offline',
                updated_at = clock_timestamp()
            WHERE device_id = %s
              AND status <> 'offline'
            """,
            (device_id,),
        )

    return {
        "checked": True,
        "offline": offline,
        "created_incidents": created_incidents,
    }


def run_offline_check() -> dict[str, int]:

    with get_connection() as connection:

        devices = connection.execute(
            """
            SELECT device_id
            FROM devices
            ORDER BY device_id
            """
        ).fetchall()

    checked = 0
    offline_devices = 0
    created_incidents = 0
    errors = 0

    # Separate transaction per device.
    for device in devices:

        device_id = device["device_id"]

        try:

            with get_connection() as connection:

                result = check_device_reporting(
                    connection,
                    device_id,
                )

            checked += int(result["checked"])
            offline_devices += int(result["offline"])
            created_incidents += result["created_incidents"]

        except Exception as exc:

            errors += 1

            logger.exception(
                "offline_device_check_failed",
                device_id=str(device_id),
                error=str(exc),
            )

    summary = {
        "checked_devices": checked,
        "offline_devices": offline_devices,
        "created_incidents": created_incidents,
        "errors": errors,
    }

    logger.info(
        "offline_check_completed",
        **summary,
    )

    return summary
