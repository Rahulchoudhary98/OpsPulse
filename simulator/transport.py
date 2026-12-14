
import httpx

from simulator.buffer import EventBuffer
from simulator.config import SimulatorConfig
from simulator.devices import SimulatedDevice


class SimulatorTransport:

    def __init__(self, config: SimulatorConfig):

        self.client = httpx.Client(
            base_url=config.api_url,
            timeout=config.request_timeout_seconds,
        )

    def register_device(
        self,
        device: SimulatedDevice,
    ) -> None:

        response = self.client.post(
            "/api/v1/devices",
            json=device.registration_payload(),
        )

        if response.status_code == 409:

            existing = self.client.get(
                f"/api/v1/devices/{device.device_id}"
            )

            existing.raise_for_status()

            if (
                existing.json()["device_type"]
                != device.device_type
            ):
                raise RuntimeError(
                    "Existing device type mismatch"
                )

            return

        response.raise_for_status()

    def flush(
        self,
        buffer: EventBuffer,
        batch_size: int,
    ) -> dict:

        batch = buffer.peek(batch_size)

        if not batch:
            return {
                "accepted": 0,
                "duplicates": 0,
                "rejected": 0,
            }

        response = self.client.post(
            "/api/v1/events/batch",
            json={
                "events": [
                    item["event"]
                    for item in batch
                ]
            },
        )

        response.raise_for_status()

        result = response.json()

        results = result["results"]

        if len(results) != len(batch):
            raise RuntimeError(
                "Batch response length mismatch"
            )

        completed_ids = []

        for item, outcome in zip(batch, results):

            status = outcome["status"]

            if status in ("accepted", "duplicate"):

                completed_ids.append(
                    item["buffer_id"]
                )

            elif status == "rejected":

                print(
                    "[REJECTED]",
                    outcome.get("reason"),
                    flush=True,
                )

                completed_ids.append(
                    item["buffer_id"]
                )

        buffer.remove(completed_ids)

        return result

    def close(self) -> None:
        self.client.close()
