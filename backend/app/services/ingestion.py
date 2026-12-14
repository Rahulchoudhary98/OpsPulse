
import json
from time import perf_counter

from psycopg.types.json import Jsonb

from app.core.config import settings
from app.core.database import get_connection
from app.core.logging import get_logger

from app.schemas.event import (
    EventCreate,
    EventIngestionResult,
)


logger = get_logger("ingestion")


def ingest_event(
    event: EventCreate,
) -> EventIngestionResult:

    start_time = perf_counter()

    # Ensure nested payload values are valid JSON.
    try:
        json.dumps(
            event.payload,
            allow_nan=False,
        )
    except (ValueError, TypeError):
        return EventIngestionResult(
            event_id=event.event_id,
            status="rejected",
            reason="Payload contains invalid JSON values",
        )

    with get_connection() as connection:

        # Lock the device row to serialize state updates.
        device = connection.execute(
            """
            SELECT device_id
            FROM devices
            WHERE device_id = %s
            FOR UPDATE
            """,
            (event.device_id,),
        ).fetchone()

        if device is None:

            return EventIngestionResult(
                event_id=event.event_id,
                status="rejected",
                reason="Device not registered",
            )

        # Insert the event only if its UUID is new.
        inserted_event = connection.execute(
            """
            INSERT INTO events (
                event_id,
                device_id,
                event_type,
                occurred_at,
                payload,
                schema_version
            )
            VALUES (%s, %s, %s, %s, %s, %s)

            ON CONFLICT (event_id)
            DO NOTHING

            RETURNING event_id, received_at
            """,
            (
                event.event_id,
                event.device_id,
                event.event_type,
                event.occurred_at,
                Jsonb(event.payload),
                event.schema_version,
            ),
        ).fetchone()

        if inserted_event is None:

            # Verify that the duplicate UUID actually
            # represents the same original event.
            existing = connection.execute(
                """
                SELECT
                    device_id,
                    event_type,
                    occurred_at,
                    payload,
                    schema_version
                FROM events
                WHERE event_id = %s
                """,
                (event.event_id,),
            ).fetchone()

            same_event = (
                existing["device_id"] == event.device_id
                and existing["event_type"] == event.event_type
                and existing["occurred_at"] == event.occurred_at
                and existing["payload"] == event.payload
                and existing["schema_version"] == event.schema_version
            )

            if not same_event:

                return EventIngestionResult(
                    event_id=event.event_id,
                    status="rejected",
                    reason="Event UUID conflicts with existing event",
                )

            return EventIngestionResult(
                event_id=event.event_id,
                status="duplicate",
                reason="Event already accepted",
            )

        # Update connectivity and timestamps.
        connection.execute(
            """
            UPDATE devices
            SET
                status = 'online',

                last_seen_at = GREATEST(
                    last_seen_at,
                    %s
                ),

                last_event_at = GREATEST(
                    last_event_at,
                    %s
                ),

                updated_at = NOW()

            WHERE device_id = %s
            """,
            (
                inserted_event["received_at"],
                event.occurred_at,
                event.device_id,
            ),
        )

        # Persist the processing job in the same
        # transaction as the event.
        connection.execute(
            """
            INSERT INTO processing_jobs (
                event_id,
                max_attempts
            )
            VALUES (%s, %s)

            ON CONFLICT (event_id)
            DO NOTHING
            """,
            (
                event.event_id,
                settings.worker_max_attempts,
            ),
        )

    # Connection context exits successfully.
    # Database transaction has committed.

    duration_ms = round(
        (perf_counter() - start_time) * 1000,
        2,
    )

    logger.info(
        "event_ingested",
        event_id=str(event.event_id),
        device_id=str(event.device_id),
        event_type=event.event_type,
        duration_ms=duration_ms,
    )

    return EventIngestionResult(
        event_id=event.event_id,
        status="accepted",
    )
