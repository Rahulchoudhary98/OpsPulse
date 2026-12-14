
from contextlib import contextmanager
from uuid import uuid4

import psycopg
import pytest

from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.core.config import settings
from app.services import notification_queue as queue


@pytest.fixture
def test_database(monkeypatch):

    schema = f"test_notifications_{uuid4().hex}"

    with psycopg.connect(
        settings.database_url,
        autocommit=True,
    ) as admin:

        admin.execute(
            sql.SQL("CREATE SCHEMA {}").format(
                sql.Identifier(schema)
            )
        )

        try:

            admin.execute(
                sql.SQL(
                    """
                    CREATE TABLE {}.notification_outbox
                    (
                        LIKE public.notification_outbox
                        INCLUDING ALL
                    )
                    """
                ).format(
                    sql.Identifier(schema)
                )
            )

            @contextmanager
            def isolated_connection():

                with psycopg.connect(
                    settings.database_url,
                    row_factory=dict_row,
                ) as conn:

                    conn.execute(
                        sql.SQL(
                            "SET LOCAL search_path TO {}"
                        ).format(
                            sql.Identifier(schema)
                        )
                    )

                    yield conn

            monkeypatch.setattr(
                queue,
                "get_connection",
                isolated_connection,
            )

            yield isolated_connection

        finally:

            admin.execute(
                sql.SQL(
                    "DROP SCHEMA {} CASCADE"
                ).format(
                    sql.Identifier(schema)
                )
            )


@pytest.fixture
def notification(test_database):

    incident_id = uuid4()

    with test_database() as conn:

        row = conn.execute(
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
            RETURNING *
            """,
            (
                incident_id,
                Jsonb({
                    "incident_id": str(incident_id),
                    "title": "Test Notification",
                    "severity": "warning",
                }),
            ),
        ).fetchone()

    return row


def get_notification(
    test_database,
    notification_id,
):

    with test_database() as conn:

        return conn.execute(
            """
            SELECT *
            FROM notification_outbox
            WHERE notification_id = %s
            """,
            (notification_id,),
        ).fetchone()


def expire_notification(
    test_database,
    notification_id,
):

    with test_database() as conn:

        conn.execute(
            """
            UPDATE notification_outbox
            SET
                locked_at =
                    clock_timestamp()
                    - INTERVAL '60 seconds',
                lease_expires_at =
                    clock_timestamp()
                    - INTERVAL '1 second'
            WHERE notification_id = %s
            """,
            (notification_id,),
        )


def test_claim_notification(
    test_database,
    notification,
):

    claimed = queue.claim_notification("worker-a")

    assert claimed["status"] == "processing"
    assert claimed["attempts"] == 1
    assert claimed["locked_by"] == "worker-a"
    assert claimed["claim_token"] is not None


def test_double_claim_prevented(
    test_database,
    notification,
):

    first = queue.claim_notification("worker-a")
    second = queue.claim_notification("worker-b")

    assert first is not None
    assert second is None


def test_successful_completion(
    test_database,
    notification,
):

    claimed = queue.claim_notification("worker-a")

    queue.mark_notification_sent(
        claimed["notification_id"],
        "worker-a",
        claimed["claim_token"],
    )

    row = get_notification(
        test_database,
        claimed["notification_id"],
    )

    assert row["status"] == "sent"
    assert row["sent_at"] is not None
    assert row["claim_token"] is None


def test_retry_scheduled(
    test_database,
    notification,
):

    claimed = queue.claim_notification("worker-a")

    row = queue.fail_notification(
        claimed["notification_id"],
        "worker-a",
        claimed["claim_token"],
        "Temporary failure",
    )

    assert row["status"] == "pending"
    assert row["attempts"] == 1
    assert row["last_error"] == "Temporary failure"
    assert row["available_at"] > row["updated_at"]


def test_retry_not_immediately_claimable(
    test_database,
    notification,
    monkeypatch,
):

    # Use a controlled retry delay to avoid
    # timing-dependent test failures.
    monkeypatch.setattr(
        queue,
        "calculate_retry_delay",
        lambda *args, **kwargs: 60.0,
    )

    claimed = queue.claim_notification("worker-a")

    assert claimed is not None

    failed = queue.fail_notification(
        claimed["notification_id"],
        "worker-a",
        claimed["claim_token"],
        "Temporary failure",
    )

    assert failed["status"] == "pending"

    assert (
        failed["available_at"]
        > failed["updated_at"]
    )

    # A notification must not be claimed before
    # its scheduled retry deadline.
    second_claim = queue.claim_notification(
        "worker-b"
    )

    assert second_claim is None

    # Simulate the retry deadline being reached
    # without waiting for 60 seconds.
    with test_database() as conn:

        conn.execute(
            """
            UPDATE notification_outbox
            SET available_at =
                clock_timestamp()
                - INTERVAL '1 second'
            WHERE notification_id = %s
            """,
            (claimed["notification_id"],),
        )

    retried = queue.claim_notification("worker-b")

    assert retried is not None

    assert (
        retried["notification_id"]
        == claimed["notification_id"]
    )

    assert retried["attempts"] == 2

    assert retried["locked_by"] == "worker-b"

    assert (
        retried["claim_token"]
        != claimed["claim_token"]
    )


def test_permanent_failure(
    test_database,
    notification,
):

    claimed = queue.claim_notification("worker-a")

    row = queue.fail_notification(
        claimed["notification_id"],
        "worker-a",
        claimed["claim_token"],
        "Unsupported channel",
        permanent=True,
    )

    assert row["status"] == "failed"
    assert row["attempts"] == 1


def test_max_attempts_exhausted(
    test_database,
    notification,
):

    with test_database() as conn:

        conn.execute(
            """
            UPDATE notification_outbox
            SET max_attempts = 1
            WHERE notification_id = %s
            """,
            (notification["notification_id"],),
        )

    claimed = queue.claim_notification("worker-a")

    row = queue.fail_notification(
        claimed["notification_id"],
        "worker-a",
        claimed["claim_token"],
        "Provider unavailable",
    )

    assert row["status"] == "failed"


def test_expired_lease_recovered(
    test_database,
    notification,
):

    claimed = queue.claim_notification("worker-a")

    expire_notification(
        test_database,
        claimed["notification_id"],
    )

    assert queue.recover_expired_notifications() == 1

    row = get_notification(
        test_database,
        claimed["notification_id"],
    )

    assert row["status"] == "pending"
    assert row["claim_token"] is None
    assert row["attempts"] == 1


def test_stale_worker_rejected(
    test_database,
    notification,
):

    first = queue.claim_notification("worker-a")

    expire_notification(
        test_database,
        first["notification_id"],
    )

    queue.recover_expired_notifications()

    second = queue.claim_notification("worker-b")

    assert (
        first["claim_token"]
        != second["claim_token"]
    )

    with pytest.raises(
        queue.LostNotificationOwnershipError
    ):

        queue.mark_notification_sent(
            first["notification_id"],
            "worker-a",
            first["claim_token"],
        )


def test_expired_final_attempt_fails(
    test_database,
    notification,
):

    with test_database() as conn:

        conn.execute(
            """
            UPDATE notification_outbox
            SET max_attempts = 1
            WHERE notification_id = %s
            """,
            (notification["notification_id"],),
        )

    claimed = queue.claim_notification("worker-a")

    expire_notification(
        test_database,
        claimed["notification_id"],
    )

    queue.recover_expired_notifications()

    row = get_notification(
        test_database,
        claimed["notification_id"],
    )

    assert row["status"] == "failed"
    assert row["attempts"] == 1
