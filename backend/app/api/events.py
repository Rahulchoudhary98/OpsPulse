
from uuid import UUID

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Response,
)

from pydantic import ValidationError

from app.core.database import get_connection

from app.schemas.event import (
    EventCreate,
    EventBatchCreate,
    EventIngestionResult,
    EventBatchResult,
    EventResponse,
)

from app.services.ingestion import ingest_event


router = APIRouter(
    prefix="/api/v1/events",
    tags=["Events"],
)


@router.post(
    "",
    response_model=EventIngestionResult,
)
def create_event(
    event: EventCreate,
    response: Response,
):

    result = ingest_event(event)

    if result.status == "accepted":
        response.status_code = 201

    elif result.status == "duplicate":
        response.status_code = 200

    elif result.reason == "Device not registered":

        raise HTTPException(
            status_code=404,
            detail=result.reason,
        )

    elif result.reason == "Event UUID conflicts with existing event":

        raise HTTPException(
            status_code=409,
            detail=result.reason,
        )

    else:

        raise HTTPException(
            status_code=422,
            detail=result.reason,
        )

    return result


@router.post(
    "/batch",
    response_model=EventBatchResult,
)
def create_event_batch(
    batch: EventBatchCreate,
):

    results = []

    for raw_event in batch.events:

        try:

            event = EventCreate.model_validate(
                raw_event
            )

        except ValidationError as exc:

            errors = []

            for error in exc.errors():

                field = ".".join(
                    str(part)
                    for part in error["loc"]
                )

                errors.append(
                    f"{field}: {error['msg']}"
                )

            try:
                event_id = UUID(
                    str(raw_event.get("event_id"))
                )
            except (ValueError, TypeError):
                event_id = None

            results.append(
                EventIngestionResult(
                    event_id=event_id,
                    status="rejected",
                    reason="; ".join(errors),
                )
            )

            continue

        result = ingest_event(event)

        results.append(result)

    return EventBatchResult(
        total=len(results),

        accepted=sum(
            r.status == "accepted"
            for r in results
        ),

        duplicates=sum(
            r.status == "duplicate"
            for r in results
        ),

        rejected=sum(
            r.status == "rejected"
            for r in results
        ),

        results=results,
    )


@router.get(
    "",
    response_model=list[EventResponse],
)
def list_events(

    device_id: UUID | None = None,

    event_type: str | None = None,

    limit: int = Query(
        100,
        ge=1,
        le=500,
    ),

    offset: int = Query(
        0,
        ge=0,
    ),
):

    query = """
        SELECT *
        FROM events
        WHERE TRUE
    """

    parameters = []

    if device_id is not None:

        query += " AND device_id = %s"

        parameters.append(device_id)

    if event_type is not None:

        query += " AND event_type = %s"

        parameters.append(event_type)

    query += """
        ORDER BY received_at DESC, event_id
        LIMIT %s OFFSET %s
    """

    parameters.extend(
        [limit, offset]
    )

    with get_connection() as connection:

        return connection.execute(
            query,
            parameters,
        ).fetchall()
