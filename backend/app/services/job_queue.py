
import random

from typing import Any
from uuid import UUID

from app.core.config import settings
from app.core.database import get_connection
from app.core.logging import get_logger


logger = get_logger("job_queue")


class LostJobOwnershipError(Exception):
    """Raised when a worker no longer owns a job."""


def calculate_retry_delay(
    attempts: int,
    base_seconds: float = 2,
    max_seconds: float = 60,
    jitter: bool = True,
) -> float:

    if attempts < 1:
        raise ValueError("Attempts must be at least 1")

    if base_seconds <= 0 or max_seconds <= 0:
        raise ValueError("Retry delays must be positive")

    delay = min(
        max_seconds,
        base_seconds * (2 ** min(attempts - 1, 60)),
    )

    if jitter:
        delay *= random.uniform(0.8, 1.2)

    return min(max_seconds, delay)


def claim_job(
    worker_id: str,
) -> dict[str, Any] | None:

    with get_connection() as connection:

        job = connection.execute(
            """
            WITH next_job AS (
                SELECT job_id
                FROM processing_jobs
                WHERE status = 'pending'
                  AND available_at <= NOW()
                  AND attempts < max_attempts
                ORDER BY
                    available_at,
                    created_at,
                    job_id
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            UPDATE processing_jobs AS j
            SET
                status = 'processing',
                attempts = j.attempts + 1,
                locked_by = %s,
                claim_token = gen_random_uuid(),
                locked_at = clock_timestamp(),
                lease_expires_at =
                    clock_timestamp()
                    + (%s * INTERVAL '1 second'),
                updated_at = clock_timestamp()
            FROM next_job
            WHERE j.job_id = next_job.job_id
            RETURNING j.*
            """,
            (
                worker_id,
                settings.worker_lease_seconds,
            ),
        ).fetchone()

    if job is not None:

        logger.info(
            "job_claimed",
            job_id=str(job["job_id"]),
            event_id=str(job["event_id"]),
            worker_id=worker_id,
            attempts=job["attempts"],
        )

    return job


def lock_owned_job(
    connection,
    job_id: UUID,
    worker_id: str,
    claim_token: UUID,
) -> dict[str, Any]:

    job = connection.execute(
        """
        SELECT *
        FROM processing_jobs
        WHERE job_id = %s
          AND status = 'processing'
          AND locked_by = %s
          AND claim_token = %s
        FOR UPDATE
        """,
        (
            job_id,
            worker_id,
            claim_token,
        ),
    ).fetchone()

    if job is None:
        raise LostJobOwnershipError(
            f"Worker no longer owns job {job_id}"
        )

    current_time = connection.execute(
        """
        SELECT clock_timestamp() AS current_time
        """
    ).fetchone()["current_time"]

    if job["lease_expires_at"] <= current_time:
        raise LostJobOwnershipError(
            f"Lease expired for job {job_id}"
        )

    return job


def complete_job(
    connection,
    job_id: UUID,
    worker_id: str,
    claim_token: UUID,
) -> None:

    lock_owned_job(
        connection,
        job_id,
        worker_id,
        claim_token,
    )

    result = connection.execute(
        """
        UPDATE processing_jobs
        SET
            status = 'completed',
            completed_at = clock_timestamp(),
            locked_by = NULL,
            claim_token = NULL,
            locked_at = NULL,
            lease_expires_at = NULL,
            last_error = NULL,
            updated_at = clock_timestamp()
        WHERE job_id = %s
          AND status = 'processing'
          AND locked_by = %s
          AND claim_token = %s
          AND lease_expires_at > clock_timestamp()
        RETURNING job_id
        """,
        (
            job_id,
            worker_id,
            claim_token,
        ),
    ).fetchone()

    if result is None:
        raise LostJobOwnershipError(
            f"Could not complete job {job_id}"
        )


def fail_job(
    job_id: UUID,
    worker_id: str,
    claim_token: UUID,
    error: str,
) -> dict[str, Any]:

    with get_connection() as connection:

        job = lock_owned_job(
            connection,
            job_id,
            worker_id,
            claim_token,
        )

        exhausted = (
            job["attempts"] >= job["max_attempts"]
        )

        if exhausted:
            new_status = "failed"
            retry_delay = 0
        else:
            new_status = "pending"

            retry_delay = calculate_retry_delay(
                attempts=job["attempts"],
                base_seconds=settings.retry_base_seconds,
                max_seconds=settings.retry_max_seconds,
            )

        updated_job = connection.execute(
            """
            UPDATE processing_jobs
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
            WHERE job_id = %s
              AND status = 'processing'
              AND locked_by = %s
              AND claim_token = %s
              AND lease_expires_at > clock_timestamp()
            RETURNING *
            """,
            (
                new_status,
                retry_delay,
                error[:2000],
                job_id,
                worker_id,
                claim_token,
            ),
        ).fetchone()

        if updated_job is None:
            raise LostJobOwnershipError(
                f"Could not fail job {job_id}"
            )

    logger.warning(
        "job_processing_failed",
        job_id=str(job_id),
        worker_id=worker_id,
        status=new_status,
        attempts=job["attempts"],
        retry_delay_seconds=round(retry_delay, 2),
    )

    return updated_job


def recover_expired_jobs() -> int:

    with get_connection() as connection:

        recovered_jobs = connection.execute(
            """
            WITH expired_jobs AS (
                SELECT job_id
                FROM processing_jobs
                WHERE status = 'processing'
                  AND lease_expires_at <= clock_timestamp()
                ORDER BY lease_expires_at
                FOR UPDATE SKIP LOCKED
                LIMIT 100
            )
            UPDATE processing_jobs AS j
            SET
                status = CASE
                    WHEN j.attempts >= j.max_attempts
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
            FROM expired_jobs
            WHERE j.job_id = expired_jobs.job_id
            RETURNING
                j.job_id,
                j.status,
                j.attempts
            """
        ).fetchall()

    for job in recovered_jobs:

        logger.warning(
            "expired_job_recovered",
            job_id=str(job["job_id"]),
            status=job["status"],
            attempts=job["attempts"],
        )

    return len(recovered_jobs)
