
from uuid import uuid4

import pytest

from app.services.notification_delivery import (
    deliver_notification,
    NotificationDeliveryError,
    PermanentNotificationDeliveryError,
)


@pytest.fixture
def notification():

    return {
        "notification_id": uuid4(),
        "channel": "simulated",
        "payload": {
            "incident_id": str(uuid4()),
            "title": "High Temperature Alert",
            "severity": "critical",
        },
    }


def test_successful_delivery(notification):

    receipt = deliver_notification(
        notification,
        failure_rate=0,
    )

    assert receipt["status"] == "delivered"
    assert receipt["provider"] == "simulated"


def test_guaranteed_failure(notification):

    with pytest.raises(NotificationDeliveryError):

        deliver_notification(
            notification,
            failure_rate=1,
        )


def test_stable_idempotency_key(notification):

    first = deliver_notification(
        notification,
        failure_rate=0,
    )

    second = deliver_notification(
        notification,
        failure_rate=0,
    )

    assert (
        first["idempotency_key"]
        == second["idempotency_key"]
    )

    assert (
        first["provider_message_id"]
        == second["provider_message_id"]
    )


def test_unsupported_channel(notification):

    notification["channel"] = "unknown"

    with pytest.raises(
        PermanentNotificationDeliveryError
    ):

        deliver_notification(
            notification,
            failure_rate=0,
        )


def test_invalid_payload(notification):

    notification["payload"] = "invalid"

    with pytest.raises(
        PermanentNotificationDeliveryError
    ):

        deliver_notification(
            notification,
            failure_rate=0,
        )


@pytest.mark.parametrize(
    "field",
    [
        "incident_id",
        "title",
        "severity",
    ],
)
def test_missing_required_field(
    notification,
    field,
):

    del notification["payload"][field]

    with pytest.raises(
        PermanentNotificationDeliveryError
    ):

        deliver_notification(
            notification,
            failure_rate=0,
        )


@pytest.mark.parametrize(
    "failure_rate",
    [-0.1, 1.1],
)
def test_invalid_failure_rate(
    notification,
    failure_rate,
):

    with pytest.raises(ValueError):

        deliver_notification(
            notification,
            failure_rate=failure_rate,
        )
