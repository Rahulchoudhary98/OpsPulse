
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.core.database import get_connection
from app.schemas.incident import (
    IncidentResponse,
    IncidentAcknowledge,
    IncidentResolve,
    IncidentStatus,
    IncidentSeverity,
)

router = APIRouter(
    prefix="/api/v1/incidents",
    tags=["Incidents"],
)


def lock_incident(connection, incident_id):
    incident = connection.execute(
        """
        SELECT device_id
        FROM incidents
        WHERE incident_id = %s
        """,
        (incident_id,),
    ).fetchone()

    if incident is None:
        raise HTTPException(
            status_code=404,
            detail="Incident not found",
        )

    # Maintain the same lock order as incident generation:
    # device first, incident second.
    connection.execute(
        """
        SELECT device_id
        FROM devices
        WHERE device_id = %s
        FOR UPDATE
        """,
        (incident["device_id"],),
    )

    return connection.execute(
        """
        SELECT *
        FROM incidents
        WHERE incident_id = %s
        FOR UPDATE
        """,
        (incident_id,),
    ).fetchone()


@router.get(
    "",
    response_model=list[IncidentResponse],
)
def list_incidents(
    status: IncidentStatus | None = None,
    severity: IncidentSeverity | None = None,
    device_id: UUID | None = None,
    rule_id: UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    conditions = []
    params = []

    for column, value in (
        ("status", status),
        ("severity", severity),
        ("device_id", device_id),
        ("rule_id", rule_id),
    ):
        if value is not None:
            conditions.append(f"{column} = %s")
            params.append(value)

    where = (
        "WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    with get_connection() as connection:
        return connection.execute(
            f"""
            SELECT *
            FROM incidents
            {where}
            ORDER BY last_detected_at DESC, incident_id
            LIMIT %s OFFSET %s
            """,
            (*params, limit, offset),
        ).fetchall()


@router.get(
    "/{incident_id}",
    response_model=IncidentResponse,
)
def get_incident(incident_id: UUID):
    with get_connection() as connection:
        incident = connection.execute(
            """
            SELECT *
            FROM incidents
            WHERE incident_id = %s
            """,
            (incident_id,),
        ).fetchone()

    if incident is None:
        raise HTTPException(
            status_code=404,
            detail="Incident not found",
        )

    return incident


@router.get("/{incident_id}/evidence")
def get_incident_evidence(
    incident_id: UUID,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    with get_connection() as connection:
        incident = connection.execute(
            """
            SELECT incident_id, evidence, rule_snapshot
            FROM incidents
            WHERE incident_id = %s
            """,
            (incident_id,),
        ).fetchone()

        if incident is None:
            raise HTTPException(
                status_code=404,
                detail="Incident not found",
            )

        events = connection.execute(
            """
            SELECT
                e.event_id,
                e.device_id,
                e.event_type,
                e.occurred_at,
                e.received_at,
                e.payload,
                ie.evaluation_details,
                ie.created_at AS linked_at
            FROM incident_events ie
            JOIN events e ON e.event_id = ie.event_id
            WHERE ie.incident_id = %s
            ORDER BY e.occurred_at DESC, e.event_id
            LIMIT %s OFFSET %s
            """,
            (incident_id, limit, offset),
        ).fetchall()

    return {
        "incident_id": incident_id,
        "latest_evidence": incident["evidence"],
        "rule_snapshot": incident["rule_snapshot"],
        "events": events,
    }


@router.post(
    "/{incident_id}/acknowledge",
    response_model=IncidentResponse,
)
def acknowledge_incident(
    incident_id: UUID,
    request: IncidentAcknowledge,
):
    with get_connection() as connection:
        incident = lock_incident(
            connection,
            incident_id,
        )

        if incident["status"] == "resolved":
            raise HTTPException(
                status_code=409,
                detail="Resolved incident cannot be acknowledged",
            )

        if incident["status"] == "acknowledged":
            return incident

        return connection.execute(
            """
            UPDATE incidents
            SET status = 'acknowledged',
                acknowledged_at = clock_timestamp(),
                acknowledged_by = %s,
                updated_at = clock_timestamp()
            WHERE incident_id = %s
            RETURNING *
            """,
            (request.operator, incident_id),
        ).fetchone()


@router.post(
    "/{incident_id}/resolve",
    response_model=IncidentResponse,
)
def resolve_incident(
    incident_id: UUID,
    request: IncidentResolve,
):
    with get_connection() as connection:
        incident = lock_incident(
            connection,
            incident_id,
        )

        if incident["status"] == "resolved":
            return incident

        return connection.execute(
            """
            UPDATE incidents
            SET status = 'resolved',
                resolved_at = clock_timestamp(),
                resolved_by = %s,
                resolution_note = %s,
                updated_at = clock_timestamp()
            WHERE incident_id = %s
            RETURNING *
            """,
            (
                request.operator,
                request.resolution_note,
                incident_id,
            ),
        ).fetchone()
