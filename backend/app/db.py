"""Database access.

The read model is immutable at runtime, so every connection is opened
read-only. That is a genuine guarantee rather than a convention: SQLite's
``mode=ro`` URI refuses writes at the driver level, so no route - however it is
written - can modify or drop a table.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, status

from .settings import Settings, get_settings

LOGGER = logging.getLogger("compass")
PUBLIC_UNAVAILABLE_MESSAGE = "Read model unavailable."


class DatabaseUnavailableError(RuntimeError):
    """Raised when the read model is missing, so the cause is obvious in logs."""


def connect(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise DatabaseUnavailableError(
            f"read model not found at {path}. Build it with `python -m etl.build_db`."
        )
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    return connection


def get_connection(settings: Settings = Depends(get_settings)) -> Iterator[sqlite3.Connection]:
    """Per-request connection.

    Opening a SQLite connection costs microseconds and sidesteps every
    cross-thread sharing problem, so there is nothing to gain from pooling here.
    """
    try:
        connection = connect(settings.database_path)
    except DatabaseUnavailableError as error:
        LOGGER.error("read model unavailable: %s", error)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=PUBLIC_UNAVAILABLE_MESSAGE,
        ) from error
    try:
        yield connection
    finally:
        connection.close()


def fetch_all(
    connection: sqlite3.Connection, sql: str, params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Run a parameterized query and return plain dicts.

    Every call site passes values through ``params``; no route interpolates
    user input into SQL. Identifiers that must be interpolated - the sort
    column, which cannot be bound - are checked against an explicit allow-list
    before they get here.
    """
    cursor = connection.execute(sql, params or {})
    try:
        return [dict(row) for row in cursor.fetchall()]
    finally:
        cursor.close()


def fetch_one(
    connection: sqlite3.Connection, sql: str, params: dict[str, Any] | None = None
) -> dict[str, Any] | None:
    cursor = connection.execute(sql, params or {})
    try:
        row = cursor.fetchone()
    finally:
        cursor.close()
    return dict(row) if row else None


def fetch_scalar(
    connection: sqlite3.Connection, sql: str, params: dict[str, Any] | None = None
) -> Any:
    row = fetch_one(connection, sql, params)
    return next(iter(row.values())) if row else None
