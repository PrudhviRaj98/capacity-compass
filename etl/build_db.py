"""Build the read model.

Run with ``python -m etl.build_db``. Reads the three CSVs, derives every figure
the API serves, and writes a self-contained SQLite database. The build is
idempotent: it always writes to a temporary file and swaps it into place, so a
failed run cannot leave a half-populated database behind a live API.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from .config import (
    AS_OF,
    DEFAULT_DB_PATH,
    ENGAGEMENT_WINDOW_DAYS,
    IMMINENT_EXPIRY_DAYS,
    MAX_PLANNING_AGE,
    MIN_PLANNING_AGE,
    TIER_ACT_NOW,
    TRAILING_MONTHS,
    WINDOW_START,
)
from .intervals import days_in_window, merge_intervals
from .loaders import (
    foster_home_placements,
    load_children,
    load_placements,
    load_providers,
)
from .metrics import (
    engagement,
    month_end,
    month_starts,
    observable_license_days,
    safe_ratio,
    triage_open_home,
)

LOGGER = logging.getLogger("etl")

STATEWIDE = "Illinois"
TEEN_AGES = range(13, 18)
TEEN_REFERENCE_AGE = 15  # a mid-teen; used as the "can this county take a teenager" test


# --------------------------------------------------------------------------
# Provider-level
# --------------------------------------------------------------------------
def build_providers(providers: pd.DataFrame, foster: pd.DataFrame) -> pd.DataFrame:
    """Attach engagement, utilization and triage to every licensed home."""
    merged_by_provider = {
        int(provider_id): merge_intervals(
            zip(group["placement_start_date"], group["placement_end_date"], strict=False)
        )
        for provider_id, group in foster.groupby("id_provider")
    }

    # A placement that is still running is right-censored at the extract end,
    # so its end date is exactly the as-of date.
    open_now = foster[foster["placement_end_date"] == AS_OF]
    children_now = open_now.groupby("id_provider")["id_child"].nunique()
    placements_total = foster.groupby("id_provider").size()
    children_total = foster.groupby("id_provider")["id_child"].nunique()

    rows: list[dict] = []
    for record in providers.itertuples(index=False):
        provider_id = int(record.id_provider)
        merged = merged_by_provider.get(provider_id, [])

        observable = observable_license_days(record.license_start_date, record.license_end_date)
        signal = engagement(
            merged,
            as_of=AS_OF,
            window_days=ENGAGEMENT_WINDOW_DAYS,
            horizon_start=max(WINDOW_START, record.license_start_date),
        )

        is_open = record.license_end_date >= AS_OF
        days_to_expiry = (record.license_end_date - AS_OF).days if is_open else None
        current_children = int(children_now.get(provider_id, 0))

        if is_open:
            decision = triage_open_home(
                days_to_expiry=days_to_expiry,
                signal=signal,
                min_age=int(record.min_age),
                max_age=int(record.max_age),
                children_now=current_children,
            )
            tier, reasons = decision.tier, decision.reasons
        else:
            tier = None
            reasons = [f"License ended {record.license_end_date.isoformat()}"]

        rows.append(
            {
                "id_provider": provider_id,
                "county": record.county_provider,
                "license_start": record.license_start_date.isoformat(),
                "license_end": record.license_end_date.isoformat(),
                "min_age": int(record.min_age),
                "max_age": int(record.max_age),
                "is_open": int(is_open),
                "days_to_expiry": days_to_expiry,
                "days_licensed_total": int(record.n_days_licensed),
                "days_licensed_observable": observable,
                "days_active": int(record.n_days_active),
                "utilization": safe_ratio(int(record.n_days_active), observable),
                "engagement_recent": signal.recent,
                "engagement_previous": signal.previous,
                "engagement_change": signal.change,
                "occupied_now": int(signal.occupied_now),
                "days_idle": signal.days_idle,
                "engagement_label": signal.label,
                "children_now": current_children,
                "placements_total": int(placements_total.get(provider_id, 0)),
                "children_total": int(children_total.get(provider_id, 0)),
                "triage_tier": tier,
                "triage_reasons": json.dumps(reasons),
            }
        )

    frame = pd.DataFrame(rows)
    _assert_reconciles(frame, providers)
    return frame


def _assert_reconciles(derived: pd.DataFrame, source: pd.DataFrame) -> None:
    """Fail the build if the derived table drifts from the source extract.

    Cheap insurance: if a future refresh changes the meaning of a column, the
    build stops rather than quietly publishing wrong numbers.
    """
    if len(derived) != len(source):
        raise AssertionError(f"provider row count changed: {len(derived)} vs {len(source)}")

    over_capacity = derived["days_active"] > derived["days_licensed_observable"]
    if over_capacity.any():
        raise AssertionError(
            f"{int(over_capacity.sum())} home(s) report more occupied days than observable licensed days"
        )

    utilization = derived["utilization"].dropna()
    if not utilization.between(0, 1).all():
        raise AssertionError("utilization fell outside [0, 1]")

    if derived.loc[derived["is_open"] == 1, "triage_tier"].isna().any():
        raise AssertionError("an open home was left untriaged")


# --------------------------------------------------------------------------
# Trends
# --------------------------------------------------------------------------
def build_supply_trend(providers: pd.DataFrame) -> pd.DataFrame:
    """Month-end licensed-home counts, plus that month's new licenses and exits.

    Evaluated on the last day of each month via boolean broadcasting - 6,063
    homes by 54 months is a trivial matrix and avoids a per-month scan.
    """
    months = month_starts(WINDOW_START, AS_OF - timedelta(days=1))
    snapshots = np.array([month_end(m) - timedelta(days=1) for m in months])
    starts_of_month = np.array(months)

    license_start = providers["license_start_date"].to_numpy()
    license_end = providers["license_end_date"].to_numpy()
    county = providers["county_provider"].to_numpy()

    # homes x months
    active = (license_start[:, None] <= snapshots[None, :]) & (license_end[:, None] > snapshots[None, :])
    started = (license_start[:, None] >= starts_of_month[None, :]) & (
        license_start[:, None] <= snapshots[None, :]
    )
    ended = (license_end[:, None] >= starts_of_month[None, :]) & (
        license_end[:, None] <= snapshots[None, :]
    )

    labels = [m.strftime("%Y-%m") for m in months]
    frames = [
        pd.DataFrame(
            {
                "scope": STATEWIDE,
                "month": labels,
                "active_homes": active.sum(axis=0),
                "new_licenses": started.sum(axis=0),
                "exits": ended.sum(axis=0),
            }
        )
    ]

    for name in pd.unique(county):
        mask = county == name
        frames.append(
            pd.DataFrame(
                {
                    "scope": name,
                    "month": labels,
                    "active_homes": active[mask].sum(axis=0),
                    "new_licenses": started[mask].sum(axis=0),
                    "exits": ended[mask].sum(axis=0),
                }
            )
        )

    trend = pd.concat(frames, ignore_index=True)
    for column in ("active_homes", "new_licenses", "exits"):
        trend[column] = trend[column].astype(int)
    return trend


# --------------------------------------------------------------------------
# Age gap
# --------------------------------------------------------------------------
def build_age_gap(providers: pd.DataFrame, children: pd.DataFrame) -> pd.DataFrame:
    """Children in care against homes willing to take them, by single year of age.

    Supply counts *open* homes only - a home whose license has lapsed is not a
    placement option. Demand uses ``most_recent_age`` because that is the age
    the child is now, which is what a matching decision turns on.
    """
    open_homes = providers[providers["license_end_date"] >= AS_OF]
    in_care = children[children["in_care"] & children["most_recent_age"].notna()]

    ages = np.arange(MIN_PLANNING_AGE, MAX_PLANNING_AGE + 1)
    min_age = open_homes["min_age"].to_numpy()
    max_age = open_homes["max_age"].to_numpy()
    accepts = (min_age[:, None] <= ages[None, :]) & (max_age[:, None] >= ages[None, :])

    home_county = open_homes["county_provider"].to_numpy()
    child_age = in_care["most_recent_age"].astype(int).to_numpy()
    child_county = in_care["removal_county"].to_numpy()

    scopes = [STATEWIDE, *sorted(set(home_county) | set(child_county))]
    rows: list[dict] = []
    for scope in scopes:
        home_mask = slice(None) if scope == STATEWIDE else (home_county == scope)
        child_mask = np.ones(len(child_age), dtype=bool) if scope == STATEWIDE else (child_county == scope)
        supply = accepts[home_mask].sum(axis=0)
        demand = np.bincount(child_age[child_mask], minlength=MAX_PLANNING_AGE + 1)[ages]
        for index, age in enumerate(ages):
            rows.append(
                {
                    "scope": scope,
                    "age": int(age),
                    "children_in_care": int(demand[index]),
                    "homes_accepting": int(supply[index]),
                }
            )
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# County roll-up
# --------------------------------------------------------------------------
def build_counties(
    providers: pd.DataFrame,
    children: pd.DataFrame,
    foster: pd.DataFrame,
    derived_providers: pd.DataFrame,
    trend: pd.DataFrame,
) -> pd.DataFrame:
    """One row per county, plus a statewide row, aligned on the same definitions."""
    names = sorted(set(providers["county_provider"]) | set(children["removal_county"]))
    trailing = set(trend["month"].unique())
    trailing = sorted(trailing)[-TRAILING_MONTHS:]

    foster = foster.copy()
    foster["stayed_in_county"] = foster["removal_county"] == foster["placement_county"]

    rows: list[dict] = []
    for scope in [STATEWIDE, *names]:
        statewide = scope == STATEWIDE
        homes = derived_providers if statewide else derived_providers[derived_providers["county"] == scope]
        kids = children if statewide else children[children["removal_county"] == scope]
        placements = foster if statewide else foster[foster["removal_county"] == scope]
        scope_trend = trend[trend["scope"] == (STATEWIDE if statewide else scope)]

        open_homes = homes[homes["is_open"] == 1]
        in_care = kids[kids["in_care"]]

        peak_row = scope_trend.loc[scope_trend["active_homes"].idxmax()] if len(scope_trend) else None
        peak = int(peak_row["active_homes"]) if peak_row is not None else 0
        current = len(open_homes)
        recent = scope_trend[scope_trend["month"].isin(trailing)]

        source_homes = providers if statewide else providers[providers["county_provider"] == scope]
        teen_homes = int(
            (
                (source_homes["min_age"] <= TEEN_REFERENCE_AGE)
                & (source_homes["max_age"] >= TEEN_REFERENCE_AGE)
                & (source_homes["license_end_date"] >= AS_OF)
            ).sum()
        )

        rows.append(
            {
                "name": scope,
                "is_statewide": int(statewide),
                "open_homes": current,
                "closed_homes": int((homes["is_open"] == 0).sum()),
                "homes_ever": len(homes),
                "peak_homes": peak,
                "peak_month": str(peak_row["month"]) if peak_row is not None else None,
                "change_from_peak_pct": _pct_change(current, peak),
                "new_licenses_12m": int(recent["new_licenses"].sum()),
                "exits_12m": int(recent["exits"].sum()),
                "net_change_12m": int(recent["new_licenses"].sum() - recent["exits"].sum()),
                "children_in_care": len(in_care),
                "children_ever": len(kids),
                "children_per_open_home": safe_ratio(len(in_care), current),
                "fh_placements": len(placements),
                "in_county_rate": (
                    float(placements["stayed_in_county"].mean()) if len(placements) else None
                ),
                "median_utilization": (
                    float(open_homes["utilization"].median()) if len(open_homes) else None
                ),
                "act_now_homes": int((open_homes["triage_tier"] == TIER_ACT_NOW).sum()),
                "expiring_90d": int((open_homes["days_to_expiry"] <= IMMINENT_EXPIRY_DAYS).sum()),
                "teen_homes": teen_homes,
                "teens_in_care": int(in_care["most_recent_age"].isin(TEEN_AGES).sum()),
            }
        )
    return pd.DataFrame(rows)


def _pct_change(current: int, peak: int) -> float | None:
    if not peak:
        return None
    return (current - peak) / peak * 100


def build_placement_flow(foster: pd.DataFrame) -> pd.DataFrame:
    """Placement counts for every origin/destination county pair."""
    return (
        foster.groupby(["removal_county", "placement_county"])
        .agg(placements=("id_child", "size"), children=("id_child", "nunique"))
        .reset_index()
    )


# --------------------------------------------------------------------------
# Wind-down evidence
# --------------------------------------------------------------------------
def build_winddown_evidence(providers: pd.DataFrame, foster: pd.DataFrame) -> pd.DataFrame:
    """Compare each home's final six months against its own earlier baseline.

    For a home that closed, the endpoint is its license end date. For a home
    still open, the endpoint is the extract end - it has not wound down, so it
    acts as the control. Homes observed for under two years are excluded
    because they have no baseline period to compare against.

    This is descriptive, not a forecast: every license end date in this extract
    is already known, so there is nothing to predict. What it establishes is
    that disengagement *precedes* exit, which is why the triage rules key off
    current engagement.
    """
    merged_by_provider = {
        int(provider_id): merge_intervals(
            zip(group["placement_start_date"], group["placement_end_date"], strict=False)
        )
        for provider_id, group in foster.groupby("id_provider")
    }

    from .intervals import days_in_window  # local import keeps the public surface small

    window = ENGAGEMENT_WINDOW_DAYS
    records: list[dict] = []
    for record in providers.itertuples(index=False):
        closed = record.license_end_date < AS_OF
        endpoint = record.license_end_date if closed else AS_OF
        observed_from = max(record.license_start_date, WINDOW_START)
        if (endpoint - observed_from).days < 730:
            continue

        merged = merged_by_provider.get(int(record.id_provider), [])
        final = days_in_window(merged, endpoint - timedelta(days=window), endpoint) / window
        baseline_end = endpoint - timedelta(days=window * 2)
        baseline = days_in_window(merged, baseline_end - timedelta(days=window), baseline_end) / window
        records.append({"closed": closed, "final": final, "baseline": baseline})

    frame = pd.DataFrame(records)
    rows = []
    for closed, label in ((True, "License ended"), (False, "License still open")):
        subset = frame[frame["closed"] == closed]
        rows.append(
            {
                "cohort": label,
                "homes": len(subset),
                "baseline_occupancy": float(subset["baseline"].mean()),
                "final_occupancy": float(subset["final"].mean()),
                "change": float((subset["final"] - subset["baseline"]).mean()),
                "share_fully_idle": float((subset["final"] == 0).mean()),
            }
        )
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------
def build_meta(
    providers: pd.DataFrame,
    children: pd.DataFrame,
    placements: pd.DataFrame,
    foster: pd.DataFrame,
) -> pd.DataFrame:
    counties = sorted(set(providers["county_provider"]) | set(children["removal_county"]))
    entries = {
        "as_of_date": AS_OF.isoformat(),
        "window_start": WINDOW_START.isoformat(),
        "engagement_window_days": str(ENGAGEMENT_WINDOW_DAYS),
        "imminent_expiry_days": str(IMMINENT_EXPIRY_DAYS),
        "source_providers": str(len(providers)),
        "source_children": str(len(children)),
        "source_placements": str(len(placements)),
        "foster_home_placements": str(len(foster)),
        "counties": str(len(counties)),
    }
    return pd.DataFrame({"key": list(entries), "value": list(entries.values())})


def validate_sources(
    providers: pd.DataFrame,
    children: pd.DataFrame,
    placements: pd.DataFrame,
    foster: pd.DataFrame,
) -> None:
    """Fail closed when relationships across the three extracts drift.

    Loader checks protect each file in isolation. These checks protect the
    claims created only after joining them: provider attribution, county
    assignment, placement chronology, current-care status, and the inferred
    definition of ``n_days_active``.
    """
    known_children = set(children["id_child"])
    unknown_children = sorted(set(placements["id_child"]) - known_children)
    if unknown_children:
        raise ValueError(
            "placement_level: placement child IDs are absent from child_level; "
            f"first offenders: {unknown_children[:5]}"
        )

    placed_children = set(placements["id_child"])
    missing_placements = sorted(known_children - placed_children)
    if missing_placements:
        raise ValueError(
            "child_level: child IDs have no placement history; "
            f"first offenders: {missing_placements[:5]}"
        )

    child_county = children.set_index("id_child")["removal_county"]
    mapped_removal_county = placements["id_child"].map(child_county)
    wrong_removal_county = mapped_removal_county != placements["removal_county"]
    if wrong_removal_county.any():
        raise ValueError(
            f"placement_level: {int(wrong_removal_county.sum())} removal_county "
            "value(s) disagree with child_level"
        )

    known_providers = set(providers["id_provider"])
    foster_provider_ids = set(foster["id_provider"].astype(int))
    unknown_providers = sorted(foster_provider_ids - known_providers)
    if unknown_providers:
        raise ValueError(
            "placement_level: foster_home provider IDs are absent from provider_level; "
            f"first offenders: {unknown_providers[:5]}"
        )

    provider_index = providers.set_index("id_provider")
    provider_county = foster["id_provider"].astype(int).map(provider_index["county_provider"])
    wrong_provider_county = provider_county != foster["placement_county"]
    if wrong_provider_county.any():
        raise ValueError(
            f"placement_level: {int(wrong_provider_county.sum())} foster_home "
            "placement_county value(s) disagree with provider_level"
        )

    license_start = foster["id_provider"].astype(int).map(provider_index["license_start_date"])
    license_end = foster["id_provider"].astype(int).map(provider_index["license_end_date"])
    outside_license = (foster["placement_start_date"] < license_start) | (
        foster["placement_end_date"] > license_end
    )
    if outside_license.any():
        raise ValueError(
            f"placement_level: {int(outside_license.sum())} foster_home placement(s) "
            "fall outside the provider license period"
        )

    ordered = placements.sort_values(["id_child", "placement_index"])
    expected_indices = ordered.groupby("id_child").cumcount() + 1
    wrong_index = ordered["placement_index"].to_numpy() != expected_indices.to_numpy()
    if wrong_index.any():
        raise ValueError(
            f"placement_level: {int(wrong_index.sum())} placement_index value(s) "
            "are not contiguous from 1 within a child's history"
        )

    prior_end = ordered.groupby("id_child")["placement_end_date"].shift()
    overlap = prior_end.notna() & (ordered["placement_start_date"] < prior_end)
    if overlap.any():
        raise ValueError(
            f"placement_level: {int(overlap.sum())} child placement episode(s) overlap"
        )

    removal_date = placements["id_child"].map(
        children.set_index("id_child")["removal_date"]
    )
    before_removal = placements["placement_start_date"] < removal_date
    if before_removal.any():
        raise ValueError(
            f"placement_level: {int(before_removal.sum())} placement(s) start before removal"
        )

    last = ordered.groupby("id_child", sort=False).tail(1).set_index("id_child")
    child_index = children.set_index("id_child")
    expected_end = child_index["discharge_date"].where(
        child_index["discharge_date"].notna(), AS_OF
    )
    actual_end = last["placement_end_date"].reindex(child_index.index)
    wrong_final_end = actual_end != expected_end
    if wrong_final_end.any():
        raise ValueError(
            f"placement_level: {int(wrong_final_end.sum())} final placement end(s) "
            "disagree with discharge/current-care status"
        )

    merged_by_provider = {
        int(provider_id): merge_intervals(
            zip(group["placement_start_date"], group["placement_end_date"], strict=False)
        )
        for provider_id, group in foster.groupby("id_provider")
    }
    active_mismatches: list[tuple[int, int, int]] = []
    for record in providers.itertuples(index=False):
        provider_id = int(record.id_provider)
        computed = days_in_window(
            merged_by_provider.get(provider_id, []), WINDOW_START, AS_OF
        )
        if computed != int(record.n_days_active):
            active_mismatches.append((provider_id, computed, int(record.n_days_active)))
    if active_mismatches:
        raise ValueError(
            "provider_level: n_days_active does not equal the union of foster_home "
            f"placement days; first offenders: {active_mismatches[:5]}"
        )


def write_database(tables: dict[str, pd.DataFrame], destination: Path) -> None:
    """Build beside the destination, then atomically replace it.

    A sibling temporary file is guaranteed to share the destination
    filesystem, so ``os.replace`` is atomic. If schema creation, inserts, or
    analysis fail, the previous read model remains untouched.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    schema = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")

    descriptor, staged_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
    )
    os.close(descriptor)
    staged = Path(staged_name)
    try:
        connection = sqlite3.connect(staged)
        try:
            connection.executescript(schema)
            for name, frame in tables.items():
                frame.to_sql(name, connection, if_exists="append", index=False)
            connection.execute("ANALYZE")
            connection.commit()
        finally:
            connection.close()

        with staged.open("rb") as handle:
            os.fsync(handle.fileno())
        staged.replace(destination)
    finally:
        staged.unlink(missing_ok=True)

    LOGGER.info("wrote %s (%.1f MB)", destination, destination.stat().st_size / 1e6)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the Capacity Compass read model.")
    parser.add_argument("--output", type=Path, default=DEFAULT_DB_PATH, help="destination .db path")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)-7s %(message)s",
    )

    LOGGER.info("loading source extracts")
    providers = load_providers()
    children = load_children()
    placements = load_placements()
    foster = foster_home_placements(placements)
    validate_sources(providers, children, placements, foster)
    LOGGER.info(
        "loaded %d providers, %d children, %d placements (%d in foster homes)",
        len(providers), len(children), len(placements), len(foster),
    )

    LOGGER.info("deriving provider metrics")
    derived_providers = build_providers(providers, foster)

    LOGGER.info("building trends")
    trend = build_supply_trend(providers)

    LOGGER.info("building county roll-up")
    counties = build_counties(providers, children, foster, derived_providers, trend)

    LOGGER.info("building age gap and placement flow")
    age_gap = build_age_gap(providers, children)
    flow = build_placement_flow(foster)

    LOGGER.info("building wind-down evidence")
    evidence = build_winddown_evidence(providers, foster)

    write_database(
        {
            "meta": build_meta(providers, children, placements, foster),
            "provider": derived_providers,
            "county": counties,
            "supply_trend": trend,
            "age_gap": age_gap,
            "placement_flow": flow,
            "winddown_evidence": evidence,
        },
        args.output,
    )

    statewide = counties[counties["is_statewide"] == 1].iloc[0]
    LOGGER.info(
        "as of %s: %d open homes (peak %d in %s, %+.1f%%), %d children in care",
        AS_OF, statewide["open_homes"], statewide["peak_homes"],
        statewide["peak_month"], statewide["change_from_peak_pct"],
        statewide["children_in_care"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
