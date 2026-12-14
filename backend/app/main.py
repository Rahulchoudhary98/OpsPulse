
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.database import (
    open_database_pool,
    close_database_pool,
)
from app.core.logging import configure_logging, get_logger

from app.api.health import router as health_router
from app.api.devices import router as devices_router
from app.api.events import router as events_router
from app.api.rules import router as rules_router
from app.api.incidents import router as incidents_router
from app.api.dashboard import router as dashboard_router
from app.api.stream import router as stream_router


settings = get_settings()

configure_logging()

logger = get_logger("application")


@asynccontextmanager
async def lifespan(app: FastAPI):

    logger.info(
        "application_starting",
        service=settings.app_name,
        environment=settings.app_env,
    )

    await run_in_threadpool(open_database_pool)

    logger.info("database_pool_initialized")

    try:
        yield

    finally:
        await run_in_threadpool(close_database_pool)

        logger.info("application_shutdown")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "OpsPulse is a real-time fleet operations platform "
        "for device telemetry, configurable rule evaluation, "
        "incident management, and reliable notifications."
    ),
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(health_router)
app.include_router(devices_router)
app.include_router(events_router)
app.include_router(rules_router)
app.include_router(incidents_router)
app.include_router(dashboard_router)
app.include_router(stream_router)


@app.get("/", tags=["Application"])
def root():
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "status": "running",
        "documentation": "/docs",
    }
