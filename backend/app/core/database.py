
from contextlib import contextmanager
from threading import Lock

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.core.config import get_settings


settings = get_settings()

pool: ConnectionPool | None = None

_pool_lock = Lock()


def create_database_pool() -> ConnectionPool:
    return ConnectionPool(
        conninfo=settings.database_url,
        min_size=settings.db_pool_min_size,
        max_size=settings.db_pool_max_size,
        kwargs={
            "row_factory": dict_row,
        },
        open=False,
        timeout=10,
    )


def open_database_pool() -> None:
    global pool

    with _pool_lock:
        if pool is not None and not pool.closed:
            return

        new_pool = create_database_pool()

        try:
            new_pool.open(wait=True)

        except Exception:
            new_pool.close()
            raise

        pool = new_pool


def close_database_pool() -> None:
    global pool

    with _pool_lock:
        if pool is not None:
            try:
                pool.close()
            finally:
                pool = None


@contextmanager
def get_connection():
    current_pool = pool

    if current_pool is None or current_pool.closed:
        raise RuntimeError(
            "Database connection pool is not initialized"
        )

    with current_pool.connection() as connection:
        yield connection


def check_database() -> bool:
    with get_connection() as connection:
        result = connection.execute(
            "SELECT 1 AS healthy"
        ).fetchone()

        return result["healthy"] == 1
