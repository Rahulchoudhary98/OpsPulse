
import json
from datetime import datetime, timezone
from typing import Any

from app.core.database import get_connection


STREAM_TOPICS = (
    "devices",
    "events",
    "incidents",
    "rules",
    "processing",
    "notifications",
)


def get_state_versions() -> dict[str, Any]:
    """
    Return lightweight state fingerprints for dashboard
    resources.

    A single SQL statement provides a consistent snapshot
    of committed database state.
    """

    with get_connection() as connection:
        return connection.execute(
            """
            SELECT
                (
                    SELECT jsonb_build_array(
                        COUNT(*),
                        MAX(updated_at)
                    )
                    FROM devices
                ) AS devices,

                (
                    SELECT jsonb_build_array(
                        COUNT(*),
                        MAX(received_at)
                    )
                    FROM events
                ) AS events,

                (
                    SELECT jsonb_build_array(
                        COUNT(*),
                        MAX(updated_at)
                    )
                    FROM incidents
                ) AS incidents,

                (
                    SELECT jsonb_build_array(
                        COUNT(*),
                        MAX(updated_at)
                    )
                    FROM rules
                ) AS rules,

                (
                    SELECT jsonb_build_array(
                        COUNT(*),
                        MAX(updated_at)
                    )
                    FROM processing_jobs
                ) AS processing,

                (
                    SELECT jsonb_build_array(
                        COUNT(*),
                        MAX(updated_at)
                    )
                    FROM notification_outbox
                ) AS notifications
            """
        ).fetchone()


def detect_changes(
    previous: dict[str, Any],
    current: dict[str, Any],
) -> list[str]:
    return [
        topic
        for topic in STREAM_TOPICS
        if previous.get(topic) != current.get(topic)
    ]


def encode_sse(
    event: str,
    data: dict[str, Any],
) -> str:
    if "\n" in event or "\r" in event:
        raise ValueError("Invalid SSE event name")

    payload = json.dumps(
        data,
        default=str,
        separators=(",", ":"),
    )

    return f"event: {event}\ndata: {payload}\n\n"


def build_stream_payload(
    changed: list[str],
) -> dict[str, Any]:
    return {
        "changed": changed,
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
    }
