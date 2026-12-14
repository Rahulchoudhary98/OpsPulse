
import argparse
import random

from dataclasses import replace
from time import monotonic, sleep

import httpx

from simulator.config import SimulatorConfig
from simulator.buffer import EventBuffer
from simulator.devices import (
    create_fleet,
    generate_fleet_events,
)
from simulator.transport import SimulatorTransport


def parse_args():

    parser = argparse.ArgumentParser(
        description="OpsPulse Fleet Simulator"
    )

    parser.add_argument(
        "--devices",
        type=int,
        default=12,
    )

    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
    )

    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000",
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
    )

    parser.add_argument(
        "--duration",
        type=float,
        default=0,
        help="Run duration in seconds; 0 means continuous",
    )

    parser.add_argument(
        "--buffer-only",
        action="store_true",
        help="Generate and persist events without sending",
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=None,
    )

    args = parser.parse_args()

    if args.devices < 1:
        parser.error("devices must be positive")

    if args.interval <= 0:
        parser.error("interval must be positive")

    if not 1 <= args.batch_size <= 500:
        parser.error("batch-size must be between 1 and 500")

    if args.duration < 0:
        parser.error("duration cannot be negative")

    return args


def run():

    args = parse_args()

    if args.seed is not None:
        random.seed(args.seed)

    config = replace(
        SimulatorConfig(),
        api_url=args.api_url,
        fleet_size=args.devices,
        interval_seconds=args.interval,
        batch_size=args.batch_size,
    )

    devices = create_fleet(config.fleet_size)

    buffer = EventBuffer(config.database_path)

    transport = SimulatorTransport(config)

    registered = False

    retry_delay = config.retry_base_seconds

    next_retry = 0.0

    started = monotonic()

    total_generated = 0
    total_accepted = 0
    total_duplicates = 0
    total_rejected = 0

    print("=" * 55)
    print("OpsPulse Fleet Simulator")
    print(f"Devices: {config.fleet_size}")
    print(f"API: {config.api_url}")
    print(f"Existing buffered events: {buffer.count()}")
    print(f"Buffer only: {args.buffer_only}")
    print("=" * 55)

    try:

        while True:

            if (
                args.duration
                and monotonic() - started >= args.duration
            ):
                break

            cycle_started = monotonic()

            events = generate_fleet_events(
                devices,
                config,
            )

            buffer.add_many(events)

            total_generated += len(events)

            if (
                not args.buffer_only
                and monotonic() >= next_retry
            ):

                try:

                    if not registered:

                        for device in devices:

                            transport.register_device(
                                device
                            )

                        registered = True

                        print(
                            "[CONNECTED] Fleet registered",
                            flush=True,
                        )

                    # Bounded burst draining.
                    for _ in range(5):

                        if buffer.count() == 0:
                            break

                        result = transport.flush(
                            buffer,
                            config.batch_size,
                        )

                        total_accepted += result["accepted"]

                        total_duplicates += result["duplicates"]

                        total_rejected += result["rejected"]

                    retry_delay = config.retry_base_seconds

                    next_retry = 0.0

                except (
                    httpx.HTTPError,
                    RuntimeError,
                ) as exc:

                    registered = False

                    delay = min(
                        config.retry_max_seconds,
                        retry_delay * random.uniform(
                            0.8,
                            1.2,
                        ),
                    )

                    next_retry = monotonic() + delay

                    print(
                        f"[RETRY] {exc} | "
                        f"retry in {delay:.1f}s",
                        flush=True,
                    )

                    retry_delay = min(
                        config.retry_max_seconds,
                        retry_delay * 2,
                    )

            print(
                f"[STATUS] "
                f"generated={total_generated} | "
                f"accepted={total_accepted} | "
                f"duplicates={total_duplicates} | "
                f"rejected={total_rejected} | "
                f"buffered={buffer.count()}",
                flush=True,
            )

            elapsed = monotonic() - cycle_started

            sleep(
                max(
                    0,
                    config.interval_seconds - elapsed,
                )
            )

    except KeyboardInterrupt:

        print("\nSimulator stopped by operator")

    finally:

        print("=" * 55)
        print(f"Generated: {total_generated}")
        print(f"Accepted: {total_accepted}")
        print(f"Duplicates: {total_duplicates}")
        print(f"Rejected: {total_rejected}")
        print(f"Persisted backlog: {buffer.count()}")
        print("=" * 55)

        transport.close()
        buffer.close()


if __name__ == "__main__":
    run()
