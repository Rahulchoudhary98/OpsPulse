
import asyncio
from time import monotonic

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.core.logging import get_logger
from app.services.realtime import (
    STREAM_TOPICS,
    get_state_versions,
    detect_changes,
    encode_sse,
    build_stream_payload,
)


router = APIRouter(
    prefix="/api/v1/stream",
    tags=["Realtime"],
)

logger = get_logger("realtime_stream")

POLL_INTERVAL_SECONDS = 1.0
HEARTBEAT_INTERVAL_SECONDS = 15.0
RESYNC_INTERVAL_SECONDS = 30.0


async def event_generator(request: Request):
    previous = None
    last_message = monotonic()
    last_resync = monotonic()

    logger.info("stream_client_connected")

    try:
        # Browser reconnection delay: 2 seconds.
        yield "retry: 2000\n\n"

        while not await request.is_disconnected():
            try:
                current = await run_in_threadpool(
                    get_state_versions
                )

                now = monotonic()

                if previous is None:
                    yield encode_sse(
                        "snapshot",
                        build_stream_payload(
                            list(STREAM_TOPICS)
                        ),
                    )

                    last_message = now
                    last_resync = now

                elif (
                    now - last_resync
                    >= RESYNC_INTERVAL_SECONDS
                ):
                    # Periodic full refresh prevents
                    # long-lived stale dashboard state.
                    yield encode_sse(
                        "snapshot",
                        build_stream_payload(
                            list(STREAM_TOPICS)
                        ),
                    )

                    last_message = now
                    last_resync = now

                else:
                    changed = detect_changes(
                        previous,
                        current,
                    )

                    if changed:
                        yield encode_sse(
                            "update",
                            build_stream_payload(changed),
                        )

                        last_message = now

                    elif (
                        now - last_message
                        >= HEARTBEAT_INTERVAL_SECONDS
                    ):
                        yield ": heartbeat\n\n"

                        last_message = now

                previous = current

            except asyncio.CancelledError:
                raise

            except Exception:
                logger.exception(
                    "stream_database_error"
                )

                yield encode_sse(
                    "stream_error",
                    {
                        "message": (
                            "Realtime data temporarily unavailable"
                        )
                    },
                )

                # Force a fresh snapshot after recovery.
                previous = None

                await asyncio.sleep(2)

                continue

            await asyncio.sleep(
                POLL_INTERVAL_SECONDS
            )

    except asyncio.CancelledError:
        raise

    finally:
        logger.info("stream_client_disconnected")


@router.get("")
async def stream_updates(request: Request):
    return StreamingResponse(
        event_generator(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
