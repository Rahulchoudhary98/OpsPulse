
from typing import Any
from uuid import UUID

from app.core.config import settings
from app.core.database import get_connection
from app.core.logging import get_logger

from app.services.job_queue import (
    calculate_retry_delay,
)


logger = get_logger("notification_queue")


class LostNotificationOwnershipError(Exception):
    pass


def claim_notification(
    worker_id: str,
) -> dict[str, Any] | None:

    with get_connection() as connection:

        notification = connection.execute(
            """
            WITH next_notification AS (
                SELECT notification_id
                FROM notification_outbox
                WHERE status = 'pending'
                  AND available_at <= clock_timestamp()
                  AND attempts < max_attempts
                ORDER BY
                    available_at,
                    created_at,
                    notification_id
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            UPDATE notification_outbox AS n
            SET
                status = 'processing',
                attempts = n.attempts + 1,
                locked_by = %s,
                claim_token = gen_random_uuid(),
                locked_at = clock_timestamp(),
                lease_expires_at =
                    clock_timestamp()
                    + (%s * INTERVAL '1 second'),
                updated_at = clock_timestamp()
            FROM next_notification
            WHERE n.notification_id =
                next_notification.notification_id
            RETURNING n.*
            """,
            (
                worker_id,
                settings.worker_lease_seconds,
            ),
        ).fetchone()

    if notification is not None:

        logger.info(
            "notification_claimed",
            notification_id=str(
                notification["notification_id"]
            ),
            worker_id=worker_id,
            attempts=notification["attempts"],
        )

    return notification


def lock_owned_notification(
    connection,
    notification_id: UUID,
    worker_id: str,
    claim_token: UUID,
) -> dict[str, Any]:

    notification = connection.execute(
        """
        SELECT *
        FROM notification_outbox
        WHERE notification_id = %s
          AND status = 'processing'
          AND locked_by = %s
          AND claim_token = %s
        FOR UPDATE
        """,
        (
            notification_id,
            worker_id,
            claim_token,
        ),
    ).fetchone()

    if notification is None:

        raise LostNotificationOwnershipError(
            "Notification ownership lost"
        )

    current_time = connection.execute(
        """
        SELECT clock_timestamp() AS current_time
        """
    ).fetchone()["current_time"]

    if notification["lease_expires_at"] <= current_time:

        raise LostNotificationOwnershipError(
            "Notification lease expired"
        )

    return notification


def mark_notification_sent(
    notification_id: UUID,
    worker_id: str,
    claim_token: UUID,
) -> None:

    with get_connection() as connection:

        lock_owned_notification(
            connection,
            notification_id,
            worker_id,
            claim_token,
        )

        updated = connection.execute(
            """
            UPDATE notification_outbox
            SET
                status = 'sent',
                sent_at = clock_timestamp(),
                locked_by = NULL,
                claim_token = NULL,
                locked_at = NULL,
                lease_expires_at = NULL,
                last_error = NULL,
                updated_at = clock_timestamp()
            WHERE notification_id = %s
              AND status = 'processing'
              AND locked_by = %s
              AND claim_token = %s
              AND lease_expires_at >
                  clock_timestamp()
            RETURNING notification_id
            """,
            (
                notification_id,
                worker_id,
                claim_token,
            ),
        ).fetchone()

        if updated is None:

            raise LostNotificationOwnershipError(
                "Cannot complete notification"
            )

    logger.info(
        "notification_marked_sent",
        notification_id=str(notification_id),
        worker_id=worker_id,
    )


def fail_notification(
    notification_id: UUID,
    worker_id: str,
    claim_token: UUID,
    error: str,
    permanent: bool = False,
) -> dict[str, Any]:

    with get_connection() as connection:

        notification = lock_owned_notification(
            connection,
            notification_id,
            worker_id,
            claim_token,
        )

        exhausted = (
            notification["attempts"]
            >= notification["max_attempts"]
        )

        if permanent or exhausted:

            new_status = "failed"
            retry_delay = 0

        else:

            new_status = "pending"

            retry_delay = calculate_retry_delay(
                attempts=notification["attempts"],
                base_seconds=(
                    settings.retry_base_seconds
                ),
                max_seconds=(
                    settings.retry_max_seconds
                ),
            )

        updated = connection.execute(
            """
            UPDATE notification_outbox
            SET
                status = %s,
                available_at =
                    clock_timestamp()
                    + (%s * INTERVAL '1 second'),
                last_error = %s,
                locked_by = NULL,
                claim_token = NULL,
                locked_at = NULL,
                lease_expires_at = NULL,
                updated_at = clock_timestamp()
            WHERE notification_id = %s
              AND status = 'processing'
              AND locked_by = %s
              AND claim_token = %s
              AND lease_expires_at >
                  clock_timestamp()
            RETURNING *
            """,
            (
                new_status,
                retry_delay,
                error[:2000],
                notification_id,
                worker_id,
                claim_token,
            ),
        ).fetchone()

        if updated is None:

            raise LostNotificationOwnershipError(
                "Cannot update failed notification"
            )

    logger.warning(
        "notification_delivery_failed",
        notification_id=str(notification_id),
        worker_id=worker_id,
        status=new_status,
        attempts=updated["attempts"],
        retry_delay_seconds=retry_delay,
        error=error,
    )

    return updated


def recover_expired_notifications() -> int:

    with get_connection() as connection:

        recovered = connection.execute(
            """
            WITH expired AS (
                SELECT notification_id
                FROM notification_outbox
                WHERE status = 'processing'
                  AND lease_expires_at
                      <= clock_timestamp()
                ORDER BY lease_expires_at
                FOR UPDATE SKIP LOCKED
                LIMIT 100
            )
            UPDATE notification_outbox AS n
            SET
                status = CASE
                    WHEN n.attempts >= n.max_attempts
                    THEN 'failed'
                    ELSE 'pending'
                END,
                available_at = clock_timestamp(),
                locked_by = NULL,
                claim_token = NULL,
                locked_at = NULL,
                lease_expires_at = NULL,
                last_error = 'Worker lease expired',
                updated_at = clock_timestamp()
            FROM expired
            WHERE n.notification_id =
                expired.notification_id
            RETURNING
                n.notification_id,
                n.status,
                n.attempts
            """
        ).fetchall()

    for notification in recovered:

        logger.warning(
            "expired_notification_recovered",
            notification_id=str(
                notification["notification_id"]
            ),
            status=notification["status"],
            attempts=notification["attempts"],
        )

    return len(recovered)
