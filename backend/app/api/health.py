
from fastapi import APIRouter, HTTPException

from app.core.config import settings
from app.core.database import check_database
from app.core.logging import get_logger


router = APIRouter(
    tags=["Health"]
)

logger = get_logger("health")


@router.get("/health")
def health():

    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
    }


@router.get("/ready")
def readiness():

    try:
        database_healthy = check_database()

    except Exception:
        logger.exception(
            "database_readiness_failed"
        )

        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        )

    if not database_healthy:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        )

    return {
        "status": "ready",
        "database": "connected",
    }
