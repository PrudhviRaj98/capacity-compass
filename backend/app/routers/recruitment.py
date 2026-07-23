"""Recruitment targeting: which county, and which age band, is short of homes.

The gap is measured per single year of age and then rolled into three bands
that map to how homes are actually recruited. Two notes on method:

* Supply counts *open* homes whose stated age preference covers the age. A
  lapsed license is not a placement option.
* A home that accepts ages 0-17 is counted in all three bands, because it
  genuinely is available for all three. The comparison across counties is
  therefore like-for-like even though the bands overlap.
"""

from __future__ import annotations

import math
import sqlite3

from fastapi import APIRouter, Depends, Query

from ..db import fetch_all, get_connection
from ..schemas import AgeGapRow, RecruitmentSummary, RecruitmentTarget

router = APIRouter(prefix="/recruitment", tags=["recruitment"])

STATEWIDE = "Illinois"

AGE_BANDS: tuple[tuple[str, int, int], ...] = (
    ("Ages 0-5", 0, 5),
    ("Ages 6-12", 6, 12),
    ("Ages 13-17", 13, 17),
)


@router.get("", response_model=RecruitmentSummary, summary="Where to recruit, and for whom")
def read_recruitment(
    limit: int = Query(25, ge=1, le=200, description="How many county/band targets to return."),
    min_children: int = Query(
        10, ge=0, description="Ignore county/band pairs below this many children in care."
    ),
    connection: sqlite3.Connection = Depends(get_connection),
) -> RecruitmentSummary:
    age_rows = fetch_all(
        connection, "SELECT scope, age, children_in_care, homes_accepting FROM age_gap"
    )
    by_scope: dict[str, dict[int, dict[str, int]]] = {}
    for row in age_rows:
        by_scope.setdefault(row["scope"], {})[row["age"]] = row

    counties = {
        row["name"]: row
        for row in fetch_all(
            connection,
            "SELECT name, in_county_rate, net_change_12m FROM county WHERE is_statewide = 0",
        )
    }

    benchmark = {
        label: _band_load(by_scope.get(STATEWIDE, {}), low, high) or 0.0
        for label, low, high in AGE_BANDS
    }

    targets: list[RecruitmentTarget] = []
    for county, county_row in counties.items():
        ages = by_scope.get(county, {})
        for label, low, high in AGE_BANDS:
            children = sum(ages.get(age, {}).get("children_in_care", 0) for age in range(low, high + 1))
            if children < min_children:
                continue

            homes = _mean_homes(ages, low, high)
            load = children / homes if homes else None
            targets.append(
                RecruitmentTarget(
                    county=county,
                    age_from=low,
                    age_to=high,
                    children_in_care=children,
                    homes_accepting=round(homes),
                    children_per_home=load,
                    homes_needed=_homes_needed(children, homes, benchmark[label]),
                    in_county_rate=county_row["in_county_rate"],
                    net_change_12m=county_row["net_change_12m"],
                )
            )

    # Rank by the number of homes that would have to be recruited to close the
    # gap - i.e. by the size of the problem, not by the ratio, so that a small
    # county with a bad ratio does not outrank a large county with a bad total.
    targets.sort(key=lambda target: (-target.homes_needed, -target.children_in_care))

    statewide = by_scope.get(STATEWIDE, {})
    statewide_gap = [
        AgeGapRow(
            age=age,
            children_in_care=row["children_in_care"],
            homes_accepting=row["homes_accepting"],
            children_per_home=(
                row["children_in_care"] / row["homes_accepting"] if row["homes_accepting"] else None
            ),
        )
        for age, row in sorted(statewide.items())
    ]

    return RecruitmentSummary(
        statewide_age_gap=statewide_gap,
        targets=targets[:limit],
        benchmark_children_per_home=benchmark,
    )


def _mean_homes(ages: dict[int, dict[str, int]], low: int, high: int) -> float:
    """Average number of open homes willing to take a child of an age in this band."""
    span = high - low + 1
    return sum(ages.get(age, {}).get("homes_accepting", 0) for age in range(low, high + 1)) / span


def _band_load(ages: dict[int, dict[str, int]], low: int, high: int) -> float | None:
    children = sum(ages.get(age, {}).get("children_in_care", 0) for age in range(low, high + 1))
    homes = _mean_homes(ages, low, high)
    return children / homes if homes else None


def _homes_needed(children: int, homes: float, benchmark: float) -> int:
    """Homes required to bring this county/band to the statewide load.

    A planning heuristic, not a forecast: it answers "how many homes would have
    had to exist for this county to be carrying the same load per home as the
    state overall", which is the question a recruitment lead can act on.
    """
    if benchmark <= 0:
        return 0
    required = math.ceil(children / benchmark)
    return max(0, required - round(homes))
