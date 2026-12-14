
import random

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from time import monotonic
from uuid import uuid4, uuid5, NAMESPACE_DNS

from simulator.config import SimulatorConfig


@dataclass
class SimulatedDevice:
    device_id: str
    name: str
    device_type: str
    location: str

    offline_until: float = 0.0

    def registration_payload(self) -> dict:
        return {
            "device_id": self.device_id,
            "name": self.name,
            "device_type": self.device_type,
            "location": self.location,
            "metadata": {
                "manufacturer": "OpsPulse Simulator",
                "simulated": True,
            },
        }


def create_fleet(
    fleet_size: int,
) -> list[SimulatedDevice]:

    device_types = [
        "temperature_sensor",
        "industrial_motor",
        "gps_tracker",
    ]

    locations = [
        "Warehouse A",
        "Warehouse B",
        "Production Floor",
        "Distribution Center",
    ]

    devices = []

    for index in range(fleet_size):

        device_type = device_types[
            index % len(device_types)
        ]

        device_id = str(
            uuid5(
                NAMESPACE_DNS,
                f"opspulse-simulator-{index}",
            )
        )

        name = (
            device_type.replace("_", " ").title()
            + f" {index + 1:02d}"
        )

        devices.append(
            SimulatedDevice(
                device_id=device_id,
                name=name,
                device_type=device_type,
                location=locations[
                    index % len(locations)
                ],
            )
        )

    return devices


def generate_event(
    device: SimulatedDevice,
    config: SimulatorConfig,
) -> dict:

    occurred_at = datetime.now(timezone.utc)

    if random.random() < config.delayed_probability:
        occurred_at -= timedelta(
            seconds=random.randint(30, 600)
        )

    if device.device_type == "temperature_sensor":

        temperature = random.uniform(25, 70)

        if (
            random.random()
            < config.threshold_probability
        ):
            temperature = random.uniform(85, 120)

        event_type = "temperature_reading"

        payload = {
            "temperature": round(temperature, 2),
            "unit": "C",
            "battery": random.randint(40, 100),
        }

    elif device.device_type == "industrial_motor":

        if random.random() < config.failure_probability:

            event_type = "motor_failure"

            payload = {
                "error_code": "MOTOR_OVERLOAD",
                "rpm": 0,
                "temperature": random.uniform(90, 130),
            }

        else:

            event_type = "motor_status"

            payload = {
                "rpm": random.randint(1200, 1800),
                "vibration": round(
                    random.uniform(0.1, 2.5),
                    2,
                ),
                "temperature": round(
                    random.uniform(35, 65),
                    2,
                ),
            }

    else:

        event_type = "gps_position"

        payload = {
            "latitude": round(
                19.076 + random.uniform(-0.1, 0.1),
                6,
            ),
            "longitude": round(
                72.877 + random.uniform(-0.1, 0.1),
                6,
            ),
            "speed_kmph": random.randint(0, 80),
        }

    return {
        "event_id": str(uuid4()),
        "device_id": device.device_id,
        "event_type": event_type,
        "occurred_at": occurred_at.isoformat(),
        "payload": payload,
        "schema_version": 1,
    }


def generate_fleet_events(
    devices: list[SimulatedDevice],
    config: SimulatorConfig,
) -> list[dict]:

    events = []
    now = monotonic()

    for device in devices:

        if device.offline_until > now:
            continue

        if random.random() < config.offline_probability:

            device.offline_until = (
                now + config.offline_duration_seconds
            )

            print(
                f"[OFFLINE] {device.name}",
                flush=True,
            )

            continue

        event = generate_event(device, config)

        events.append(event)

        if random.random() < config.duplicate_probability:

            events.append(event.copy())

        if random.random() < config.malformed_probability:

            malformed = event.copy()

            malformed["event_id"] = "invalid-uuid"

            events.append(malformed)

    return events
