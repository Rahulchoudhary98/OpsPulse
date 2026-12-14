
import random

from typing import Any

from app.core.config import settings
from app.core.logging import get_logger


logger = get_logger("notification_delivery")


class NotificationDeliveryError(Exception):
    pass


class PermanentNotificationDeliveryError(
    NotificationDeliveryError
):
    pass


def deliver_notification(
    notification: dict[str, Any],
    failure_rate: float | None = None,
) -> dict[str, Any]:

    if failure_rate is None:

        failure_rate = (
            settings.notification_failure_rate
        )

    if not 0 <= failure_rate <= 1:

        raise ValueError(
            "Failure rate must be between 0 and 1"
        )

    notification_id = str(
        notification["notification_id"]
    )

    channel = notification["channel"]

    payload = notification["payload"]

    if channel != "simulated":

        raise PermanentNotificationDeliveryError(
            f"Unsupported channel: {channel}"
        )

    if not isinstance(payload, dict):

        raise PermanentNotificationDeliveryError(
            "Notification payload must be an object"
        )

    required_fields = (
        "incident_id",
        "title",
        "severity",
    )

    missing_fields = [
        field
        for field in required_fields
        if not payload.get(field)
    ]

    if missing_fields:

        raise PermanentNotificationDeliveryError(
            f"Missing notification fields: "
            f"{', '.join(missing_fields)}"
        )

    # Simulate a temporary provider failure.
    if random.random() < failure_rate:

        raise NotificationDeliveryError(
            "Simulated notification provider failure"
        )

    # Stable key for a future provider integration.
    idempotency_key = notification_id

    receipt = {
        "notification_id": notification_id,
        "channel": channel,
        "provider": "simulated",
        "provider_message_id": (
            f"sim-{notification_id}"
        ),
        "idempotency_key": idempotency_key,
        "status": "delivered",
    }

    logger.info(
        "simulated_notification_delivered",
        notification_id=notification_id,
        incident_id=payload["incident_id"],
        title=payload["title"],
        severity=payload["severity"],
        provider_message_id=(
            receipt["provider_message_id"]
        ),
    )

    return receipt
