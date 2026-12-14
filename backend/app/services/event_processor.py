
from time import perf_counter
from typing import Any

from app.core.database import get_connection
from app.core.logging import get_logger

from app.schemas.rule import RuleResponse

from app.services.rule_engine import evaluate_event

from app.services.incident_service import (
    generate_event_incident,
)

from app.services.job_queue import (
    lock_owned_job,
    complete_job,
)


logger = get_logger("event_processor")


def process_claimed_job(
    job: dict[str, Any],
    worker_id: str,
) -> dict[str, Any]:

    start_time = perf_counter()

    job_id = job["job_id"]
    event_id = job["event_id"]
    claim_token = job["claim_token"]

    evaluated_rules = 0
    matched_rules = 0
    created_incidents = 0
    evidence_added = 0

    with get_connection() as connection:

        # Verify that this processing attempt still
        # owns the job and holds a valid lease.
        lock_owned_job(
            connection,
            job_id,
            worker_id,
            claim_token,
        )

        # Fetch the original telemetry event.
        event = connection.execute(
            """
            SELECT *
            FROM events
            WHERE event_id = %s
            """,
            (event_id,),
        ).fetchone()

        if event is None:
            raise RuntimeError(
                f"Event {event_id} not found"
            )

        # Lock the device to serialize processing
        # for events belonging to the same device.
        device = connection.execute(
            """
            SELECT *
            FROM devices
            WHERE device_id = %s
            FOR UPDATE
            """,
            (event["device_id"],),
        ).fetchone()

        if device is None:
            raise RuntimeError(
                f"Device {event['device_id']} not found"
            )

        # Fetch enabled event-driven rules.
        # Missing-reporting rules are handled by
        # a separate periodic monitoring worker.
        rule_rows = connection.execute(
            """
            SELECT *
            FROM rules
            WHERE enabled = TRUE
              AND rule_type IN (
                  'threshold',
                  'event_type'
              )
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
                device["device_id"],
                device["device_type"],
            ),
        ).fetchall()

        for rule_row in rule_rows:

            rule = RuleResponse.model_validate(
                rule_row
            )

            evaluation = evaluate_event(
                rule,
                event,
                device,
            )

            evaluated_rules += 1

            if not evaluation.matched:
                continue

            matched_rules += 1

            result = generate_event_incident(
                connection,
                rule,
                event,
                evaluation,
            )

            if result.created:
                created_incidents += 1

            if result.evidence_added:
                evidence_added += 1

        # Incident creation, evidence, notifications
        # and job completion share this transaction.
        complete_job(
            connection,
            job_id,
            worker_id,
            claim_token,
        )

    # Logging occurs after the transaction commits.
    duration_ms = round(
        (perf_counter() - start_time) * 1000,
        2,
    )

    summary = {
        "job_id": str(job_id),
        "event_id": str(event_id),
        "worker_id": worker_id,
        "evaluated_rules": evaluated_rules,
        "matched_rules": matched_rules,
        "created_incidents": created_incidents,
        "evidence_added": evidence_added,
        "duration_ms": duration_ms,
    }

    logger.info(
        "event_processing_completed",
        **summary,
    )

    return summary
