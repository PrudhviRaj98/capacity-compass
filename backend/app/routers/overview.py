"""Statewide picture: is capacity growing or shrinking, and what is due next."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from ..db import fetch_all, fetch_one, fetch_scalar, get_connection
from ..schemas import ExpiryBucket, Meta, Overview

router = APIRouter(tags=["overview"])

STATEWIDE = "Illinois"

# The renewal calendar staff actually work to: this week, this month, this
# quarter, and everything beyond.
EXPIRY_BUCKETS: tuple[tuple[str, int, int | None], ...] = (
    ("Within 30 days", 0, 30),
    ("31-60 days", 31, 60),
    ("61-90 days", 61, 90),
    ("91-180 days", 91, 180),
    ("Over 180 days", 181, None),
)


@router.get("/meta", response_model=Meta, summary="Extract boundaries and row counts")
def read_meta(connection: sqlite3.Connection = Depends(get_connection)) -> Meta:
    rows = fetch_all(connection, "SELECT key, value FROM meta")
    return Meta.model_validate({row["key"]: row["value"] for row in rows})


@router.get("/overview", response_model=Overview, summary="Statewide capacity position")
def read_overview(connection: sqlite3.Connection = Depends(get_connection)) -> Overview:
    summary = fetch_one(connection, "SELECT * FROM county WHERE is_statewide = 1")
    as_of = fetch_scalar(connection, "SELECT value FROM meta WHERE key = 'as_of_date'")

    trend = fetch_all(
        connection,
        """
        SELECT month, active_homes, new_licenses, exits
        FROM supply_trend
        WHERE scope = :scope
        ORDER BY month
        """,
        {"scope": STATEWIDE},
    )

    triage_counts = {
        row["triage_tier"]: row["homes"]
        for row in fetch_all(
            connection,
            """
            SELECT triage_tier, COUNT(*) AS homes
            FROM provider
            WHERE is_open = 1 AND triage_tier IS NOT NULL
            GROUP BY triage_tier
            """,
        )
    }

    occupied_now = fetch_scalar(
        connection, "SELECT COUNT(*) FROM provider WHERE is_open = 1 AND occupied_now = 1"
    )

    return Overview(
        as_of_date=as_of,
        homes_occupied_now=occupied_now,
        trend=trend,
        expiry_schedule=_expiry_schedule(connection),
        triage_counts=triage_counts,
        winddown=fetch_all(connection, "SELECT * FROM winddown_evidence ORDER BY cohort"),
        **summary,
    )


def _expiry_schedule(connection: sqlite3.Connection) -> list[ExpiryBucket]:
    """How many open licenses fall due in each part of the renewal calendar."""
    buckets: list[ExpiryBucket] = []
    for label, days_from, days_to in EXPIRY_BUCKETS:
        if days_to is None:
            clause = "days_to_expiry >= :days_from"
            params = {"days_from": days_from}
        else:
            clause = "days_to_expiry BETWEEN :days_from AND :days_to"
            params = {"days_from": days_from, "days_to": days_to}

        homes = fetch_scalar(
            connection,
            f"SELECT COUNT(*) FROM provider WHERE is_open = 1 AND {clause}",
            params,
        )
        buckets.append(ExpiryBucket(label=label, days_from=days_from, days_to=days_to, homes=homes))
    return buckets
