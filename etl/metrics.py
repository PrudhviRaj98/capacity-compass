"""Derived measures.

Two ideas do most of the work here.

**Occupancy is a union, not a sum.** ``n_days_active`` counts days on which a
home had at least one child placed. 58.6% of homes host children concurrently,
so summing ``placement_length`` overstates their contribution. Every figure in
this module goes through :func:`~etl.intervals.merge_intervals` first, which
reproduces ``n_days_active`` exactly for all 6,063 homes.

**License days must be clipped to the window.** ``n_days_licensed`` is the full
license span, and for 4,622 of 6,063 homes (76%) that span starts before
2022-01-01 or ends after 2026-07-01. Dividing occupied days by the raw span
therefore charges a home for time we cannot see; it understates 1,180 homes by
more than ten percentage points. Utilization here uses *observable* license
days instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from .config import (
    AS_OF,
    DECLINE_THRESHOLD,
    DISENGAGED_THRESHOLD,
    ENGAGEMENT_WINDOW_DAYS,
    IMMINENT_EXPIRY_DAYS,
    NARROW_AGE_BAND_YEARS,
    TIER_ACT_NOW,
    TIER_CONFIRM,
    TIER_REACH_OUT,
    TIER_ROUTINE,
    WINDOW_START,
)
from .intervals import Interval, covers, days_in_window, last_end_before


def observable_license_days(
    license_start: date,
    license_end: date,
    window_start: date = WINDOW_START,
    window_end: date = AS_OF,
) -> int:
    """Licensed days that fall inside the observation window.

    This is the correct denominator for utilization: it is the only period over
    which we could possibly have seen the home take a placement.
    """
    lo = max(license_start, window_start)
    hi = min(license_end, window_end)
    return (hi - lo).days if hi > lo else 0


def safe_ratio(numerator: float, denominator: float) -> float | None:
    """Divide, returning None rather than raising or producing inf on a zero denominator."""
    if not denominator:
        return None
    return numerator / denominator


@dataclass(frozen=True)
class EngagementSignal:
    """How occupied a home has been recently, and which way it is moving."""

    recent: float          # share of the last 180 days with a child placed
    previous: float        # the 180 days before that
    change: float          # recent - previous, in share points
    occupied_now: bool
    days_idle: int | None  # days since a child was last placed; None if never

    @property
    def is_disengaged(self) -> bool:
        return self.recent < DISENGAGED_THRESHOLD

    @property
    def is_declining(self) -> bool:
        return self.change <= DECLINE_THRESHOLD

    @property
    def needs_attention(self) -> bool:
        return self.is_disengaged or self.is_declining

    @property
    def label(self) -> str:
        if self.occupied_now:
            return "Currently placed"
        if self.days_idle is None:
            return "Never placed"
        if self.days_idle < 90:
            return "Recently vacant"
        if self.days_idle < 180:
            return "Vacant 3-6 months"
        return "Vacant 6+ months"


def engagement(
    merged: list[Interval],
    as_of: date = AS_OF,
    window_days: int = ENGAGEMENT_WINDOW_DAYS,
    horizon_start: date = WINDOW_START,
) -> EngagementSignal:
    """Occupancy over the two most recent comparison windows.

    Each window is shortened to the part that lies inside the observation
    period, so a home licensed part-way through is measured against the time we
    could actually observe rather than being penalised for the gap.
    """
    recent_start = max(as_of - timedelta(days=window_days), horizon_start)
    previous_start = max(as_of - timedelta(days=window_days * 2), horizon_start)
    previous_end = max(recent_start, previous_start)

    recent_span = (as_of - recent_start).days
    previous_span = (previous_end - previous_start).days

    recent = safe_ratio(days_in_window(merged, recent_start, as_of), recent_span) or 0.0
    previous = safe_ratio(days_in_window(merged, previous_start, previous_end), previous_span)

    # With no comparable prior window there is no trend to report, so treat the
    # home as flat rather than inventing a decline.
    change = 0.0 if previous is None else recent - previous

    occupied = covers(merged, as_of - timedelta(days=1))
    if occupied:
        days_idle: int | None = 0
    else:
        last_end = last_end_before(merged, as_of)
        days_idle = None if last_end is None else (as_of - last_end).days

    return EngagementSignal(
        recent=recent,
        previous=previous if previous is not None else recent,
        change=change,
        occupied_now=occupied,
        days_idle=days_idle,
    )


@dataclass(frozen=True)
class Triage:
    """Which bucket of the renewal pipeline a home falls into, and why."""

    tier: str
    reasons: list[str] = field(default_factory=list)


def triage_open_home(
    days_to_expiry: int,
    signal: EngagementSignal,
    min_age: int,
    max_age: int,
    children_now: int,
) -> Triage:
    """Sort an open license into a work queue.

    The tiers correspond to different actions rather than different scores:

    ``Act now``          expiring within 90 days *and* showing disengagement -
                         the homes most likely to be lost by default.
    ``Reach out``        disengaged, but with runway to re-engage them.
    ``Confirm renewal``  engaged and expiring soon; light-touch paperwork.
    ``Routine``          engaged, with time in hand.
    """
    imminent = days_to_expiry <= IMMINENT_EXPIRY_DAYS
    flagged = signal.needs_attention

    if imminent and flagged:
        tier = TIER_ACT_NOW
    elif flagged:
        tier = TIER_REACH_OUT
    elif imminent:
        tier = TIER_CONFIRM
    else:
        tier = TIER_ROUTINE

    return Triage(tier=tier, reasons=_reasons(days_to_expiry, signal, min_age, max_age, children_now))


def _reasons(
    days_to_expiry: int,
    signal: EngagementSignal,
    min_age: int,
    max_age: int,
    children_now: int,
) -> list[str]:
    """Plain-language explanations, ordered most to least decision-relevant.

    Written for licensing staff, not analysts: no ratios, no jargon, and every
    statement is something the reader could verify from the case file.
    """
    reasons: list[str] = []

    if days_to_expiry <= 0:
        reasons.append("License expires today")
    elif days_to_expiry == 1:
        reasons.append("License expires tomorrow")
    elif days_to_expiry <= IMMINENT_EXPIRY_DAYS:
        reasons.append(f"License expires in {days_to_expiry} days")

    if signal.days_idle is None:
        reasons.append("Has never taken a placement")
    elif not signal.occupied_now:
        if signal.days_idle < 90:
            reasons.append(f"Empty for {signal.days_idle} days since the last placement ended")
        else:
            months = round(signal.days_idle / 30)
            reasons.append(f"Empty for about {months} months")

    if signal.is_disengaged and signal.occupied_now:
        reasons.append(
            f"Occupied only {round(signal.recent * 100)}% of the last six months"
        )

    if signal.is_declining:
        drop = round(abs(signal.change) * 100)
        reasons.append(f"Occupancy down {drop} points against the previous six months")

    if children_now:
        noun = "child" if children_now == 1 else "children"
        reasons.append(f"Currently caring for {children_now} {noun}")

    if (max_age - min_age) <= NARROW_AGE_BAND_YEARS:
        reasons.append(f"Accepts a narrow age range only (ages {min_age}-{max_age})")

    return reasons


def month_starts(start: date, end: date) -> list[date]:
    """First day of every month from ``start``'s month through ``end``'s month."""
    months: list[date] = []
    cursor = date(start.year, start.month, 1)
    while cursor <= end:
        months.append(cursor)
        cursor = date(cursor.year + (cursor.month == 12), (cursor.month % 12) + 1, 1)
    return months


def month_end(month_start: date) -> date:
    """Exclusive end of the month beginning at ``month_start``."""
    return date(month_start.year + (month_start.month == 12), (month_start.month % 12) + 1, 1)


def accepts_age(min_age: int, max_age: int, age: int) -> bool:
    """Whether a home's stated preference covers a child of this age."""
    return min_age <= age <= max_age
