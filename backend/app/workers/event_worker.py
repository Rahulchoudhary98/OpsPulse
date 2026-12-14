
import os
import signal
import socket

from threading import Event
from time import monotonic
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

from app.services.job_queue import (
    claim_job,
    fail_job,
    recover_expired_jobs,
    LostJobOwnershipError,
)

from app.services.event_processor import (
    process_claimed_job,
)


logger = get_logger("event_worker")

shutdown_event = Event()


def create_worker_id() -> str:

    return (
        f"event-{socket.gethostname()}-"
        f"{os.getpid()}-"
        f"{uuid4().hex[:8]}"
    )[:150]


def handle_shutdown(signum, frame):

    shutdown_event.set()


def register_signal_handlers():

    signal.signal(
        signal.SIGINT,
        handle_shutdown,
    )

    signal.signal(
        signal.SIGTERM,
        handle_shutdown,
    )


def run_worker():

    configure_logging()

    worker_id = create_worker_id()

    register_signal_handlers()

    recovery_interval = 5.0

    next_recovery_at = 0.0

    logger.info(
        "event_worker_starting",
        worker_id=worker_id,
        poll_interval=settings.worker_poll_interval,
        lease_seconds=settings.worker_lease_seconds,
    )

    open_database_pool()

    try:

        logger.info(
            "event_worker_ready",
            worker_id=worker_id,
        )

        while not shutdown_event.is_set():

            try:

                # Recover abandoned jobs periodically.
                current_time = monotonic()

                if current_time >= next_recovery_at:

                    recovered = recover_expired_jobs()

                    next_recovery_at = (
                        current_time
                        + recovery_interval
                    )

                    if recovered:

                        logger.info(
                            "job_recovery_completed",
                            worker_id=worker_id,
                            recovered_jobs=recovered,
                        )

                # Claim one available job.
                job = claim_job(worker_id)

                if job is None:

                    shutdown_event.wait(
                        settings.worker_poll_interval
                    )

                    continue

                # Process the claimed job.
                try:

                    process_claimed_job(
                        job,
                        worker_id,
                    )

                except LostJobOwnershipError as exc:

                    logger.warning(
                        "job_ownership_lost",
                        worker_id=worker_id,
                        job_id=str(job["job_id"]),
                        error=str(exc),
                    )

                except Exception as exc:

                    logger.exception(
                        "event_processing_error",
                        worker_id=worker_id,
                        job_id=str(job["job_id"]),
                        event_id=str(job["event_id"]),
                        error=str(exc),
                    )

                    try:

                        fail_job(
                            job_id=job["job_id"],
                            worker_id=worker_id,
                            claim_token=job["claim_token"],
                            error=str(exc),
                        )

                    except LostJobOwnershipError:

                        logger.warning(
                            "job_failure_update_skipped",
                            worker_id=worker_id,
                            job_id=str(job["job_id"]),
                            reason="Worker ownership lost",
                        )

            except Exception as exc:

                # Prevent a temporary database failure
                # from terminating the worker loop.
                logger.exception(
                    "worker_loop_error",
                    worker_id=worker_id,
                    error=str(exc),
                )

                shutdown_event.wait(2.0)

    finally:

        close_database_pool()

        logger.info(
            "event_worker_stopped",
            worker_id=worker_id,
        )


if __name__ == "__main__":

    run_worker()
