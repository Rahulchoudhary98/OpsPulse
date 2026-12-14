
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.core.config import get_settings
from app.services import job_queue
from app.services import notification_queue


@pytest.fixture
def isolated_database(monkeypatch):
    settings = get_settings()
    schema = f"test_reliability_{uuid4().hex}"

    with psycopg.connect(
        settings.database_url,
        autocommit=True,
    ) as admin:
        admin.execute(f"CREATE SCHEMA {schema}")

        for table in (
            "processing_jobs",
            "notification_outbox",
        ):
            admin.execute(
                f"""
                CREATE TABLE {schema}.{table}
                (LIKE public.{table} INCLUDING ALL)
                """
            )

    @contextmanager
    def isolated_connection():
        with psycopg.connect(
            settings.database_url,
            row_factory=dict_row,
        ) as connection:
            connection.execute(
                f"SET LOCAL search_path TO {schema}"
            )
            yield connection

    monkeypatch.setattr(
        job_queue,
        "get_connection",
        isolated_connection,
    )

    monkeypatch.setattr(
        notification_queue,
        "get_connection",
        isolated_connection,
    )

    try:
        yield isolated_connection
    finally:
        with psycopg.connect(
            settings.database_url,
            autocommit=True,
        ) as admin:
            admin.execute(
                f"DROP SCHEMA {schema} CASCADE"
            )


def create_job(database, max_attempts=5):
    with database() as connection:
        return connection.execute(
            """
            INSERT INTO processing_jobs (
                event_id,
                max_attempts
            )
            VALUES (%s, %s)
            RETURNING *
            """,
            (uuid4(), max_attempts),
        ).fetchone()


def get_job(database, job_id):
    with database() as connection:
        return connection.execute(
            """
            SELECT *
            FROM processing_jobs
            WHERE job_id = %s
            """,
            (job_id,),
        ).fetchone()


def expire_job(database, job_id):
    with database() as connection:
        connection.execute(
            """
            UPDATE processing_jobs
            SET locked_at =
                    clock_timestamp() - INTERVAL '60 seconds',
                lease_expires_at =
                    clock_timestamp() - INTERVAL '1 second'
            WHERE job_id = %s
            """,
            (job_id,),
        )


def create_notification(database):
    incident_id = uuid4()

    with database() as connection:
        return connection.execute(
            """
            INSERT INTO notification_outbox (
                incident_id,
                notification_type,
                channel,
                payload
            )
            VALUES (%s, %s, %s, %s)
            RETURNING *
            """,
            (
                incident_id,
                "incident_created",
                "simulated",
                Jsonb({
                    "incident_id": str(incident_id),
                    "title": "Reliability test",
                    "severity": "critical",
                }),
            ),
        ).fetchone()


def concurrent_claims(claim_function, workers=4):
    barrier = Barrier(workers)

    def claim(index):
        barrier.wait(timeout=30)
        return claim_function(f"worker-{index}")

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:
        return list(
            executor.map(claim, range(workers))
        )


def test_only_one_worker_claims_single_job(
    isolated_database,
):
    job = create_job(isolated_database)

    results = concurrent_claims(
        job_queue.claim_job
    )

    claimed = [
        result for result in results
        if result is not None
    ]

    assert len(claimed) == 1
    assert claimed[0]["job_id"] == job["job_id"]
    assert claimed[0]["attempts"] == 1
    assert claimed[0]["status"] == "processing"


def test_workers_claim_distinct_jobs(
    isolated_database,
):
    jobs = [
        create_job(isolated_database)
        for _ in range(4)
    ]

    results = concurrent_claims(
        job_queue.claim_job
    )

    claimed = [
        result for result in results
        if result is not None
    ]

    assert len(claimed) == 4

    assert {
        result["job_id"]
        for result in claimed
    } == {
        job["job_id"]
        for job in jobs
    }

    assert all(
        result["attempts"] == 1
        for result in claimed
    )


def test_worker_crash_and_lease_recovery(
    isolated_database,
):
    job = create_job(isolated_database)

    first = job_queue.claim_job("crashed-worker")

    assert first["status"] == "processing"

    expire_job(
        isolated_database,
        job["job_id"],
    )

    recovered = job_queue.recover_expired_jobs()

    assert recovered == 1

    pending = get_job(
        isolated_database,
        job["job_id"],
    )

    assert pending["status"] == "pending"
    assert pending["attempts"] == 1
    assert pending["claim_token"] is None

    second = job_queue.claim_job(
        "replacement-worker"
    )

    assert second["job_id"] == job["job_id"]
    assert second["attempts"] == 2
    assert (
        second["claim_token"]
        != first["claim_token"]
    )

    with isolated_database() as connection:
        job_queue.complete_job(
            connection,
            second["job_id"],
            "replacement-worker",
            second["claim_token"],
        )

    completed = get_job(
        isolated_database,
        job["job_id"],
    )

    assert completed["status"] == "completed"
    assert completed["attempts"] == 2
    assert completed["completed_at"] is not None


def test_stale_worker_cannot_complete_job(
    isolated_database,
):
    job = create_job(isolated_database)

    old = job_queue.claim_job("old-worker")

    expire_job(
        isolated_database,
        job["job_id"],
    )

    job_queue.recover_expired_jobs()

    new = job_queue.claim_job("new-worker")

    with pytest.raises(
        job_queue.LostJobOwnershipError
    ):
        with isolated_database() as connection:
            job_queue.complete_job(
                connection,
                old["job_id"],
                "old-worker",
                old["claim_token"],
            )

    current = get_job(
        isolated_database,
        job["job_id"],
    )

    assert current["status"] == "processing"
    assert current["locked_by"] == "new-worker"
    assert (
        current["claim_token"]
        == new["claim_token"]
    )


def test_stale_worker_cannot_fail_job(
    isolated_database,
):
    job = create_job(isolated_database)

    old = job_queue.claim_job("old-worker")

    expire_job(
        isolated_database,
        job["job_id"],
    )

    job_queue.recover_expired_jobs()

    job_queue.claim_job("new-worker")

    with pytest.raises(
        job_queue.LostJobOwnershipError
    ):
        job_queue.fail_job(
            old["job_id"],
            "old-worker",
            old["claim_token"],
            "Stale worker error",
        )

    current = get_job(
        isolated_database,
        job["job_id"],
    )

    assert current["status"] == "processing"
    assert current["locked_by"] == "new-worker"


def test_expired_final_attempt_becomes_failed(
    isolated_database,
):
    job = create_job(
        isolated_database,
        max_attempts=1,
    )

    job_queue.claim_job("crashed-worker")

    expire_job(
        isolated_database,
        job["job_id"],
    )

    job_queue.recover_expired_jobs()

    current = get_job(
        isolated_database,
        job["job_id"],
    )

    assert current["status"] == "failed"
    assert current["attempts"] == 1
    assert current["claim_token"] is None
    assert current["last_error"] is not None

    assert job_queue.claim_job("new-worker") is None


def test_job_completion_rolls_back_on_failure(
    isolated_database,
):
    job = create_job(isolated_database)

    claimed = job_queue.claim_job("worker-a")

    with pytest.raises(RuntimeError):
        with isolated_database() as connection:
            job_queue.complete_job(
                connection,
                job["job_id"],
                "worker-a",
                claimed["claim_token"],
            )

            raise RuntimeError(
                "Simulated transaction failure"
            )

    current = get_job(
        isolated_database,
        job["job_id"],
    )

    assert current["status"] == "processing"
    assert current["completed_at"] is None
    assert (
        current["claim_token"]
        == claimed["claim_token"]
    )


def test_concurrent_notification_claim(
    isolated_database,
):
    notification = create_notification(
        isolated_database
    )

    results = concurrent_claims(
        notification_queue.claim_notification
    )

    claimed = [
        result for result in results
        if result is not None
    ]

    assert len(claimed) == 1

    assert (
        claimed[0]["notification_id"]
        == notification["notification_id"]
    )

    assert claimed[0]["attempts"] == 1
    assert claimed[0]["status"] == "processing"


def test_concurrent_notifications_are_distinct(
    isolated_database,
):
    notifications = [
        create_notification(isolated_database)
        for _ in range(4)
    ]

    results = concurrent_claims(
        notification_queue.claim_notification
    )

    claimed = [
        result for result in results
        if result is not None
    ]

    assert len(claimed) == 4

    assert {
        result["notification_id"]
        for result in claimed
    } == {
        notification["notification_id"]
        for notification in notifications
    }


def test_notification_completion_after_recovery(
    isolated_database,
):
    notification = create_notification(
        isolated_database
    )

    first = notification_queue.claim_notification(
        "crashed-worker"
    )

    with isolated_database() as connection:
        connection.execute(
            """
            UPDATE notification_outbox
            SET locked_at =
                    clock_timestamp() - INTERVAL '60 seconds',
                lease_expires_at =
                    clock_timestamp() - INTERVAL '1 second'
            WHERE notification_id = %s
            """,
            (notification["notification_id"],),
        )

    assert (
        notification_queue
        .recover_expired_notifications()
        == 1
    )

    second = notification_queue.claim_notification(
        "replacement-worker"
    )

    assert second["attempts"] == 2

    assert (
        first["claim_token"]
        != second["claim_token"]
    )

    notification_queue.mark_notification_sent(
        second["notification_id"],
        "replacement-worker",
        second["claim_token"],
    )

    with isolated_database() as connection:
        current = connection.execute(
            """
            SELECT *
            FROM notification_outbox
            WHERE notification_id = %s
            """,
            (notification["notification_id"],),
        ).fetchone()

    assert current["status"] == "sent"
    assert current["attempts"] == 2
    assert current["sent_at"] is not None
    assert current["claim_token"] is None
