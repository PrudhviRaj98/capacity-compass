"""Half-open date-interval arithmetic.

Every placement in the source data is a half-open interval ``[start, end)``:
``placement_length`` equals ``end - start`` for all 51,994 rows, and a child
discharged on day *D* has their final placement end on day *D*. Treating the
end date as exclusive is therefore the encoding the data already uses, and it
is what makes back-to-back placements sum correctly instead of double-counting
the changeover day.

The functions here are deliberately free of pandas so they can be unit-tested
in isolation and reasoned about line by line.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date

Interval = tuple[date, date]


def merge_intervals(intervals: Iterable[Interval]) -> list[Interval]:
    """Collapse overlapping/adjacent intervals into a minimal disjoint set.

    A foster home may host several children at once. ``n_days_active`` counts
    *days on which the home had at least one placement*, so concurrent
    placements must be unioned rather than summed. 58.6% of licensed homes in
    this dataset have at least one overlap, so the distinction is material.

    Zero-length and inverted intervals are dropped: they contribute no days.
    """
    ordered = sorted((s, e) for s, e in intervals if e > s)
    if not ordered:
        return []

    merged: list[Interval] = [ordered[0]]
    for start, end in ordered[1:]:
        last_start, last_end = merged[-1]
        if start > last_end:
            # Genuine gap - the home was empty for at least one day.
            merged.append((start, end))
        elif end > last_end:
            # Overlapping or touching: extend the run.
            merged[-1] = (last_start, end)
    return merged


def days_in_window(merged: Sequence[Interval], window_start: date, window_end: date) -> int:
    """Count days covered by ``merged`` that fall inside ``[window_start, window_end)``.

    ``merged`` must already be disjoint and sorted (i.e. the output of
    :func:`merge_intervals`); this lets the caller merge once and then query
    many windows cheaply, which the risk calibration relies on.
    """
    if window_end <= window_start:
        return 0

    total = 0
    for start, end in merged:
        if end <= window_start:
            continue
        if start >= window_end:
            break  # sorted, so nothing later can overlap either
        lo = start if start > window_start else window_start
        hi = end if end < window_end else window_end
        total += (hi - lo).days
    return total


def covers(merged: Sequence[Interval], moment: date) -> bool:
    """True if ``moment`` falls inside one of the intervals (end-exclusive)."""
    return any(start <= moment < end for start, end in merged)


def last_end_before(merged: Sequence[Interval], moment: date) -> date | None:
    """Latest interval end at or before ``moment``, or None if never occupied.

    Used to measure how long a home has been sitting empty. Interval ends after
    ``moment`` are clipped to ``moment`` so that a home occupied *on* the as-of
    date reports zero idle days rather than a negative number.
    """
    latest: date | None = None
    for start, end in merged:
        if start >= moment:
            break
        clipped = end if end < moment else moment
        if latest is None or clipped > latest:
            latest = clipped
    return latest


def overlap_days(a_start: date, a_end: date, b_start: date, b_end: date) -> int:
    """Days shared by two half-open intervals; 0 if they do not overlap."""
    lo = a_start if a_start > b_start else b_start
    hi = a_end if a_end < b_end else b_end
    return (hi - lo).days if hi > lo else 0
