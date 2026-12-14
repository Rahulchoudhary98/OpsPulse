
from fastapi import APIRouter

from app.core.database import get_connection

router = APIRouter(
    prefix="/api/v1/dashboard",
    tags=["Dashboard"],
)


@router.get("/stats")
def get_dashboard_stats():
    with get_connection() as connection:
        stats = connection.execute(
            """
            SELECT
                clock_timestamp() AS generated_at,

                (
                    SELECT jsonb_build_object(
                        'total', COUNT(*),
                        'online', COUNT(*) FILTER (
                            WHERE status = 'online'
                        ),
                        'offline', COUNT(*) FILTER (
                            WHERE status = 'offline'
                        ),
                        'unknown', COUNT(*) FILTER (
                            WHERE status = 'unknown'
                        )
                    )
                    FROM devices
                ) AS devices,

                (
                    SELECT jsonb_build_object(
                        'total', COUNT(*),
                        'last_hour', COUNT(*) FILTER (
                            WHERE received_at >=
                                NOW() - INTERVAL '1 hour'
                        ),
                        'last_24_hours', COUNT(*) FILTER (
                            WHERE received_at >=
                                NOW() - INTERVAL '24 hours'
                        )
                    )
                    FROM events
                ) AS events,

                (
                    SELECT jsonb_build_object(
                        'total', COUNT(*),
                        'open', COUNT(*) FILTER (
                            WHERE status = 'open'
                        ),
                        'acknowledged', COUNT(*) FILTER (
                            WHERE status = 'acknowledged'
                        ),
                        'resolved', COUNT(*) FILTER (
                            WHERE status = 'resolved'
                        ),
                        'critical_active', COUNT(*) FILTER (
                            WHERE severity = 'critical'
                            AND status IN (
                                'open', 'acknowledged'
                            )
                        )
                    )
                    FROM incidents
                ) AS incidents,

                (
                    SELECT jsonb_build_object(
                        'total', COUNT(*),
                        'enabled', COUNT(*) FILTER (
                            WHERE enabled
                        ),
                        'disabled', COUNT(*) FILTER (
                            WHERE NOT enabled
                        )
                    )
                    FROM rules
                ) AS rules,

                (
                    SELECT jsonb_build_object(
                        'pending', COUNT(*) FILTER (
                            WHERE status = 'pending'
                        ),
                        'processing', COUNT(*) FILTER (
                            WHERE status = 'processing'
                        ),
                        'completed', COUNT(*) FILTER (
                            WHERE status = 'completed'
                        ),
                        'failed', COUNT(*) FILTER (
                            WHERE status = 'failed'
                        )
                    )
                    FROM processing_jobs
                ) AS processing,

                (
                    SELECT jsonb_build_object(
                        'pending', COUNT(*) FILTER (
                            WHERE status = 'pending'
                        ),
                        'processing', COUNT(*) FILTER (
                            WHERE status = 'processing'
                        ),
                        'sent', COUNT(*) FILTER (
                            WHERE status = 'sent'
                        ),
                        'failed', COUNT(*) FILTER (
                            WHERE status = 'failed'
                        )
                    )
                    FROM notification_outbox
                ) AS notifications
            """
        ).fetchone()

    return stats
