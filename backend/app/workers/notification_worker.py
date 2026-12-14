
import os
import signal
import socket

from threading import Event
from time import monotonic, perf_counter
from uuid import uuid4

from app.core.config import settings

from app.core.database import (
    open_database_pool,
    close_database_pool,
)

from app.core.logging import (
    configure_logging,
    get_logger,
)

from app.services.notification_queue import (
    claim_notification,
    mark_notification_sent,
    fail_notification,
    recover_expired_notifications,
    LostNotificationOwnershipError,
)

from app.services.notification_delivery import (
    deliver_notification,
    PermanentNotificationDeliveryError,
)


logger = get_logger("notification_worker")

shutdown_event = Event()


def create_worker_id() -> str:

    return (
        f"notification-{socket.gethostname()}-"
        f"{os.getpid()}-"
        f"{uuid4().hex[:8]}"
    )[:150]


def handle_shutdown(signum, frame):

    shutdown_event.set()


def process_notification(
    notification,
    worker_id: str,
):

    start_time = perf_counter()

    notification_id = (
        notification["notification_id"]
    )

    claim_token = notification["claim_token"]

    try:

        receipt = deliver_notification(
            notification
        )

    except PermanentNotificationDeliveryError as exc:

        fail_notification(
            notification_id=notification_id,
            worker_id=worker_id,
            claim_token=claim_token,
            error=str(exc),
            permanent=True,
        )

        return

    except Exception as exc:

        fail_notification(
            notification_id=notification_id,
            worker_id=worker_id,
            claim_token=claim_token,
            error=str(exc),
        )

        return

    # Delivery occurs outside a database transaction.
    # Persist successful delivery separately.
    mark_notification_sent(
        notification_id=notification_id,
        worker_id=worker_id,
        claim_token=claim_token,
    )

    duration_ms = round(
        (perf_counter() - start_time) * 1000,
        2,
    )

    logger.info(
        "notification_processing_completed",
        notification_id=str(notification_id),
        worker_id=worker_id,
        provider_message_id=(
            receipt["provider_message_id"]
        ),
        duration_ms=duration_ms,
    )


def run_worker():

    configure_logging()

    worker_id = create_worker_id()

    signal.signal(
        signal.SIGINT,
        handle_shutdown,
    )

    signal.signal(
        signal.SIGTERM,
        handle_shutdown,
    )

    recovery_interval = 5.0

    next_recovery_at = 0.0

    logger.info(
        "notification_worker_starting",
        worker_id=worker_id,
        failure_rate=(
            settings.notification_failure_rate
        ),
        poll_interval=(
            settings.worker_poll_interval
        ),
    )

    open_database_pool()

    try:

        logger.info(
            "notification_worker_ready",
            worker_id=worker_id,
        )

        while not shutdown_event.is_set():

            try:

                current_time = monotonic()

                if current_time >= next_recovery_at:

                    recover_expired_notifications()

                    next_recovery_at = (
                        current_time
                        + recovery_interval
                    )

                notification = claim_notification(
                    worker_id
                )

                if notification is None:

                    shutdown_event.wait(
                        settings.worker_poll_interval
                    )

                    continue

                try:

                    process_notification(
                        notification,
                        worker_id,
                    )

                except LostNotificationOwnershipError as exc:

                    logger.warning(
                        "notification_ownership_lost",
                        notification_id=str(
                            notification[
                                "notification_id"
                            ]
                        ),
                        worker_id=worker_id,
                        error=str(exc),
                    )

            except Exception as exc:

                logger.exception(
                    "notification_worker_error",
                    worker_id=worker_id,
                    error=str(exc),
                )

                shutdown_event.wait(2.0)

    finally:

        close_database_pool()

        logger.info(
            "notification_worker_stopped",
            worker_id=worker_id,
        )


if __name__ == "__main__":

    run_worker()
