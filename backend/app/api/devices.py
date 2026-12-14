
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
)

from psycopg.types.json import Jsonb

from app.core.database import get_connection
from app.core.logging import get_logger

from app.schemas.device import (
    DeviceCreate,
    DeviceResponse,
)


router = APIRouter(
    prefix="/api/v1/devices",
    tags=["Devices"],
)

logger = get_logger("devices")


@router.post(
    "",
    response_model=DeviceResponse,
    status_code=201,
)
def register_device(device: DeviceCreate):

    device_id = device.device_id or uuid4()

    with get_connection() as connection:

        result = connection.execute(
            """
            INSERT INTO devices (
                device_id,
                name,
                device_type,
                location,
                metadata
            )
            VALUES (%s, %s, %s, %s, %s)

            ON CONFLICT (device_id)
            DO NOTHING

            RETURNING *
            """,
            (
                device_id,
                device.name,
                device.device_type,
                device.location,
                Jsonb(device.metadata),
            ),
        ).fetchone()

        if result is None:
            raise HTTPException(
                status_code=409,
                detail="Device ID already registered",
            )

    logger.info(
        "device_registered",
        device_id=str(device_id),
        device_type=device.device_type,
    )

    return result


@router.get(
    "",
    response_model=list[DeviceResponse],
)
def list_devices(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):

    with get_connection() as connection:

        return connection.execute(
            """
            SELECT *
            FROM devices
            ORDER BY created_at DESC, device_id
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        ).fetchall()


@router.get(
    "/{device_id}",
    response_model=DeviceResponse,
)
def get_device(device_id: UUID):

    with get_connection() as connection:

        device = connection.execute(
            """
            SELECT *
            FROM devices
            WHERE device_id = %s
            """,
            (device_id,),
        ).fetchone()

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="Device not found",
        )

    return device
