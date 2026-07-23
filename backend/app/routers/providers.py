"""The renewal worklist: which licensed homes need attention, and why."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from ..db import fetch_all, fetch_one, fetch_scalar, get_connection
from ..schemas import ProviderPage, ProviderRow, TriageTier
from ..settings import Settings, get_settings

router = APIRouter(prefix="/providers", tags=["providers"])

SORTABLE_COLUMNS = frozenset(
    {
        "days_to_expiry", "engagement_recent", "engagement_change", "utilization",
        "county", "id_provider", "children_now", "days_idle", "license_end",
    }
)

# Act now first, then the rest in the order a worker would pick them up.
TIER_RANK_SQL = """
    CASE triage_tier
        WHEN 'Act now' THEN 0
        WHEN 'Reach out' THEN 1
        WHEN 'Confirm renewal' THEN 2
        WHEN 'Routine' THEN 3
        ELSE 4
    END
"""


@router.get("", response_model=ProviderPage, summary="Filterable list of homes")
def list_providers(
    county: str | None = Query(None, max_length=60),
    tier: TriageTier | None = Query(None, description="Restrict to one triage tier."),
    status_filter: str = Query("open", alias="status", pattern="^(open|closed|all)$"),
    expiring_within: int | None = Query(
        None, ge=0, le=3650, description="Only licenses expiring within this many days."
    ),
    max_engagement: float | None = Query(
        None, ge=0, le=1, description="Only homes occupied at most this share of the last six months."
    ),
    declining_only: bool = Query(False, description="Only homes whose occupancy is falling."),
    accepts_age: int | None = Query(
        None, ge=0, le=18, description="Only homes whose stated age range covers this age."
    ),
    search: str | None = Query(None, max_length=32, description="Match on provider ID."),
    sort: str = Query("days_to_expiry"),
    order: str = Query("asc", pattern="^(asc|desc)$"),
    limit: int = Query(50, ge=1),
    offset: int = Query(0, ge=0),
    connection: sqlite3.Connection = Depends(get_connection),
    settings: Settings = Depends(get_settings),
) -> ProviderPage:
    if sort not in SORTABLE_COLUMNS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Cannot sort by {sort!r}. Allowed: {sorted(SORTABLE_COLUMNS)}",
        )
    limit = min(limit, settings.max_page_size)

    clauses: list[str] = []
    params: dict[str, Any] = {}

    if status_filter == "open":
        clauses.append("is_open = 1")
    elif status_filter == "closed":
        clauses.append("is_open = 0")

    if county:
        clauses.append("county = :county")
        params["county"] = county
    if tier:
        clauses.append("triage_tier = :tier")
        params["tier"] = tier.value
    if expiring_within is not None:
        clauses.append("days_to_expiry IS NOT NULL AND days_to_expiry <= :expiring_within")
        params["expiring_within"] = expiring_within
    if max_engagement is not None:
        clauses.append("engagement_recent <= :max_engagement")
        params["max_engagement"] = max_engagement
    if declining_only:
        clauses.append("engagement_change < 0")
    if accepts_age is not None:
        clauses.append("min_age <= :accepts_age AND max_age >= :accepts_age")
        params["accepts_age"] = accepts_age
    if search:
        digits = search.strip()
        if not digits.isdigit():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Search accepts a provider ID (digits only).",
            )
        clauses.append("CAST(id_provider AS TEXT) LIKE :search")
        params["search"] = f"{digits}%"

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = fetch_scalar(connection, f"SELECT COUNT(*) FROM provider {where}", params)

    direction = "DESC" if order == "desc" else "ASC"
    rows = fetch_all(
        connection,
        f"""
        SELECT * FROM provider
        {where}
        ORDER BY {TIER_RANK_SQL}, {sort} {direction} NULLS LAST, id_provider ASC
        LIMIT :limit OFFSET :offset
        """,
        {**params, "limit": limit, "offset": offset},
    )

    return ProviderPage(
        items=[_to_row(row) for row in rows], total=total, limit=limit, offset=offset
    )


@router.get("/{id_provider}", response_model=ProviderRow, summary="One home")
def read_provider(
    id_provider: int = Path(ge=1),
    connection: sqlite3.Connection = Depends(get_connection),
) -> ProviderRow:
    row = fetch_one(
        connection, "SELECT * FROM provider WHERE id_provider = :id", {"id": id_provider}
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"No home with ID {id_provider}."
        )
    return _to_row(row)


def _to_row(row: dict[str, Any]) -> ProviderRow:
    """Widen the stored row into the API shape.

    ``triage_reasons`` is stored as a JSON string because SQLite has no array
    type; it is decoded here so the contract exposes a real list.
    """
    return ProviderRow.model_validate(
        {
            **row,
            "occupied_now": bool(row["occupied_now"]),
            "triage_reasons": json.loads(row["triage_reasons"]),
        }
    )
