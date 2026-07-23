"""County view: local supply, local demand, and where children actually go."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from ..db import fetch_all, fetch_one, get_connection
from ..schemas import AgeGapRow, CountyDetail, CountySummary, FlowRow

router = APIRouter(prefix="/counties", tags=["counties"])

STATEWIDE = "Illinois"

# Sorting has to interpolate a column name, which cannot be bound as a
# parameter, so the accepted values are fixed here and nowhere else.
SORTABLE_COLUMNS = frozenset(
    {
        "name", "open_homes", "children_in_care", "children_per_open_home",
        "in_county_rate", "net_change_12m", "change_from_peak_pct",
        "median_utilization", "act_now_homes", "expiring_90d", "teens_in_care",
    }
)


@router.get("", response_model=list[CountySummary], summary="All counties")
def list_counties(
    sort: str = Query("children_in_care", description="Column to order by."),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    min_children: int = Query(0, ge=0, description="Hide counties below this many children in care."),
    connection: sqlite3.Connection = Depends(get_connection),
) -> list[CountySummary]:
    if sort not in SORTABLE_COLUMNS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Cannot sort by {sort!r}. Allowed: {sorted(SORTABLE_COLUMNS)}",
        )

    direction = "DESC" if order == "desc" else "ASC"
    rows = fetch_all(
        connection,
        f"""
        SELECT * FROM county
        WHERE is_statewide = 0 AND children_in_care >= :min_children
        ORDER BY {sort} {direction} NULLS LAST, name ASC
        """,
        {"min_children": min_children},
    )
    return [CountySummary.model_validate(row) for row in rows]


@router.get("/{name}", response_model=CountyDetail, summary="One county in detail")
def read_county(
    name: str = Path(min_length=1, max_length=60),
    flow_limit: int = Query(8, ge=1, le=50, description="How many destination counties to return."),
    connection: sqlite3.Connection = Depends(get_connection),
) -> CountyDetail:
    summary = fetch_one(connection, "SELECT * FROM county WHERE name = :name", {"name": name})
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"No county named {name!r}."
        )

    statewide = bool(summary["is_statewide"])
    scope = STATEWIDE if statewide else name

    trend = fetch_all(
        connection,
        "SELECT month, active_homes, new_licenses, exits FROM supply_trend "
        "WHERE scope = :scope ORDER BY month",
        {"scope": scope},
    )

    age_gap = [
        AgeGapRow(
            age=row["age"],
            children_in_care=row["children_in_care"],
            homes_accepting=row["homes_accepting"],
            children_per_home=(
                row["children_in_care"] / row["homes_accepting"] if row["homes_accepting"] else None
            ),
        )
        for row in fetch_all(
            connection,
            "SELECT age, children_in_care, homes_accepting FROM age_gap "
            "WHERE scope = :scope ORDER BY age",
            {"scope": scope},
        )
    ]

    triage_counts = {
        row["triage_tier"]: row["homes"]
        for row in fetch_all(
            connection,
            f"""
            SELECT triage_tier, COUNT(*) AS homes
            FROM provider
            WHERE is_open = 1 AND triage_tier IS NOT NULL
              {"" if statewide else "AND county = :county"}
            GROUP BY triage_tier
            """,
            {} if statewide else {"county": name},
        )
    }

    return CountyDetail(
        summary=CountySummary.model_validate(summary),
        trend=trend,
        age_gap=age_gap,
        sends_children_to=_flow(connection, name, "removal_county", "placement_county",
                                statewide, flow_limit),
        receives_children_from=_flow(connection, name, "placement_county", "removal_county",
                                     statewide, flow_limit),
        triage_counts=triage_counts,
    )


def _flow(
    connection: sqlite3.Connection,
    name: str,
    filter_column: str,
    result_column: str,
    statewide: bool,
    limit: int,
) -> list[FlowRow]:
    """Aggregate placement movement in one direction.

    ``filter_column`` and ``result_column`` are chosen by this module, never by
    the caller, so interpolating them is safe.
    """
    if statewide:
        return []

    rows = fetch_all(
        connection,
        f"""
        SELECT {result_column} AS county, placements, children
        FROM placement_flow
        WHERE {filter_column} = :name
        ORDER BY placements DESC
        LIMIT :limit
        """,
        {"name": name, "limit": limit},
    )

    total = fetch_one(
        connection,
        f"SELECT SUM(placements) AS total FROM placement_flow WHERE {filter_column} = :name",
        {"name": name},
    )
    denominator = (total or {}).get("total") or 0

    return [
        FlowRow(
            county=row["county"],
            placements=row["placements"],
            children=row["children"],
            share=row["placements"] / denominator if denominator else 0.0,
        )
        for row in rows
    ]
