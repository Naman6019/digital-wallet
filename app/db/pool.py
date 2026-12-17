"""PostgreSQL connection pool management."""

from __future__ import annotations

from psycopg_pool import ConnectionPool

from app.config import settings


pool: ConnectionPool | None = None


def init_pool(dsn: str | None = None, min_size: int = 2, max_size: int = 20) -> ConnectionPool:
    global pool
    if pool is None:
        pool = ConnectionPool(
            conninfo=dsn or settings.database_url,
            min_size=min_size,
            max_size=max_size,
            open=True,
        )
    return pool


def close_pool() -> None:
    global pool
    if pool is not None:
        pool.close()
        pool = None


def get_pool() -> ConnectionPool:
    if pool is None:
        return init_pool()
    return pool
