
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from psycopg.types.json import Jsonb

from app.core.database import get_connection
from app.schemas.rule import RuleCreate, RuleResponse

router = APIRouter(
    prefix="/api/v1/rules",
    tags=["Rules"],
)


class RuleEnabledUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


def validate_device(connection, device_id):
    if device_id is None:
        return

    device = connection.execute(
        "SELECT device_id FROM devices WHERE device_id = %s",
        (device_id,),
    ).fetchone()

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="Device not found",
        )


@router.get("", response_model=list[RuleResponse])
def list_rules(
    enabled: bool | None = None,
    rule_type: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    conditions = []
    params = []

    if enabled is not None:
        conditions.append("enabled = %s")
        params.append(enabled)

    if rule_type is not None:
        conditions.append("rule_type = %s")
        params.append(rule_type)

    where = (
        "WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    with get_connection() as connection:
        return connection.execute(
            f"""
            SELECT *
            FROM rules
            {where}
            ORDER BY created_at DESC, rule_id
            LIMIT %s OFFSET %s
            """,
            (*params, limit, offset),
        ).fetchall()


@router.post(
    "",
    response_model=RuleResponse,
    status_code=201,
)
def create_rule(rule: RuleCreate):
    with get_connection() as connection:
        validate_device(connection, rule.device_id)

        return connection.execute(
            """
            INSERT INTO rules (
                name,
                description,
                rule_type,
                device_type,
                device_id,
                severity,
                configuration,
                enabled
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                rule.name,
                rule.description,
                rule.rule_type,
                rule.device_type,
                rule.device_id,
                rule.severity,
                Jsonb(rule.configuration),
                rule.enabled,
            ),
        ).fetchone()


@router.get(
    "/{rule_id}",
    response_model=RuleResponse,
)
def get_rule(rule_id: UUID):
    with get_connection() as connection:
        rule = connection.execute(
            "SELECT * FROM rules WHERE rule_id = %s",
            (rule_id,),
        ).fetchone()

    if rule is None:
        raise HTTPException(
            status_code=404,
            detail="Rule not found",
        )

    return rule


@router.put(
    "/{rule_id}",
    response_model=RuleResponse,
)
def update_rule(rule_id: UUID, rule: RuleCreate):
    with get_connection() as connection:
        validate_device(connection, rule.device_id)

        updated = connection.execute(
            """
            UPDATE rules
            SET name = %s,
                description = %s,
                rule_type = %s,
                device_type = %s,
                device_id = %s,
                severity = %s,
                configuration = %s,
                enabled = %s,
                updated_at = clock_timestamp()
            WHERE rule_id = %s
            RETURNING *
            """,
            (
                rule.name,
                rule.description,
                rule.rule_type,
                rule.device_type,
                rule.device_id,
                rule.severity,
                Jsonb(rule.configuration),
                rule.enabled,
                rule_id,
            ),
        ).fetchone()

        if updated is None:
            raise HTTPException(
                status_code=404,
                detail="Rule not found",
            )

        return updated


@router.patch(
    "/{rule_id}/enabled",
    response_model=RuleResponse,
)
def set_rule_enabled(
    rule_id: UUID,
    update: RuleEnabledUpdate,
):
    with get_connection() as connection:
        rule = connection.execute(
            """
            UPDATE rules
            SET enabled = %s,
                updated_at = clock_timestamp()
            WHERE rule_id = %s
            RETURNING *
            """,
            (update.enabled, rule_id),
        ).fetchone()

        if rule is None:
            raise HTTPException(
                status_code=404,
                detail="Rule not found",
            )

        return rule
