
import signal

from threading import Event

from app.core.config import settings

from app.core.database import (
    open_database_pool,
    close_database_pool,
)

from app.core.logging import (
    configure_logging,
    get_logger,
)

from app.services.offline_monitor import (
    run_offline_check,
)


logger = get_logger("offline_worker")

shutdown_event = Event()


def handle_shutdown(signum, frame):

    shutdown_event.set()


def run_worker():

    configure_logging()

    signal.signal(
        signal.SIGINT,
        handle_shutdown,
    )

    signal.signal(
        signal.SIGTERM,
        handle_shutdown,
    )

    logger.info(
        "offline_worker_starting",
        check_interval_seconds=(
            settings.offline_check_interval
        ),
    )

    open_database_pool()

    try:

        logger.info("offline_worker_ready")

        while not shutdown_event.is_set():

            try:

                run_offline_check()

            except Exception as exc:

                logger.exception(
                    "offline_worker_error",
                    error=str(exc),
                )

            shutdown_event.wait(
                settings.offline_check_interval
            )

    finally:

        close_database_pool()

        logger.info(
            "offline_worker_stopped"
        )


if __name__ == "__main__":

    run_worker()
