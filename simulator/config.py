
from dataclasses import dataclass


@dataclass(frozen=True)
class SimulatorConfig:
    api_url: str = "http://127.0.0.1:8000"

    fleet_size: int = 12
    interval_seconds: float = 2.0

    batch_size: int = 100

    database_path: str = (
        "simulator/data/buffer.db"
    )

    threshold_probability: float = 0.15
    failure_probability: float = 0.03
    duplicate_probability: float = 0.05
    malformed_probability: float = 0.02
    delayed_probability: float = 0.10

    offline_probability: float = 0.01
    offline_duration_seconds: float = 150.0

    retry_base_seconds: float = 2.0
    retry_max_seconds: float = 60.0

    request_timeout_seconds: float = 10.0
