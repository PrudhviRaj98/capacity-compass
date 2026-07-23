"""Interval arithmetic.

These functions underpin every occupancy figure in the product, so the edge
cases are tested directly rather than only through the numbers they produce.
"""

from datetime import date

import pytest

from etl.intervals import (
    covers,
    days_in_window,
    last_end_before,
    merge_intervals,
    overlap_days,
)


def d(day: int, month: int = 1, year: int = 2024) -> date:
    return date(year, month, day)


class TestMergeIntervals:
    def test_disjoint_intervals_are_preserved(self):
        assert merge_intervals([(d(1), d(5)), (d(10), d(15))]) == [(d(1), d(5)), (d(10), d(15))]

    def test_overlapping_intervals_collapse(self):
        assert merge_intervals([(d(1), d(10)), (d(5), d(15))]) == [(d(1), d(15))]

    def test_touching_intervals_collapse(self):
        """A placement ending the day the next begins is continuous occupancy."""
        assert merge_intervals([(d(1), d(5)), (d(5), d(9))]) == [(d(1), d(9))]

    def test_a_one_day_gap_is_kept(self):
        assert merge_intervals([(d(1), d(5)), (d(6), d(9))]) == [(d(1), d(5)), (d(6), d(9))]

    def test_fully_contained_interval_is_absorbed(self):
        assert merge_intervals([(d(1), d(20)), (d(5), d(8))]) == [(d(1), d(20))]

    def test_unsorted_input_is_handled(self):
        assert merge_intervals([(d(10), d(15)), (d(1), d(5))]) == [(d(1), d(5)), (d(10), d(15))]

    def test_zero_length_intervals_are_dropped(self):
        assert merge_intervals([(d(1), d(1)), (d(3), d(5))]) == [(d(3), d(5))]

    def test_inverted_intervals_are_dropped(self):
        assert merge_intervals([(d(9), d(2))]) == []

    def test_empty_input(self):
        assert merge_intervals([]) == []

    def test_many_overlaps_collapse_to_one(self):
        intervals = [(d(day), d(day + 5)) for day in range(1, 20)]
        assert merge_intervals(intervals) == [(d(1), d(24))]

    def test_duplicate_intervals(self):
        assert merge_intervals([(d(1), d(5)), (d(1), d(5))]) == [(d(1), d(5))]


class TestDaysInWindow:
    @pytest.fixture
    def merged(self):
        return merge_intervals([(d(5), d(10)), (d(20), d(25))])

    def test_window_covering_everything(self, merged):
        assert days_in_window(merged, d(1), d(31)) == 10

    def test_window_clipping_both_ends(self, merged):
        assert days_in_window(merged, d(7), d(22)) == 5  # 7-10 is 3, 20-22 is 2

    def test_window_entirely_inside_a_gap(self, merged):
        assert days_in_window(merged, d(12), d(18)) == 0

    def test_window_entirely_before(self, merged):
        assert days_in_window(merged, d(1), d(4)) == 0

    def test_window_entirely_after(self, merged):
        assert days_in_window(merged, d(26), d(31)) == 0

    def test_zero_width_window(self, merged):
        assert days_in_window(merged, d(7), d(7)) == 0

    def test_inverted_window(self, merged):
        assert days_in_window(merged, d(20), d(10)) == 0

    def test_end_is_exclusive(self):
        assert days_in_window([(d(1), d(2))], d(1), d(2)) == 1

    def test_empty_intervals(self):
        assert days_in_window([], d(1), d(31)) == 0


class TestCovers:
    def test_start_is_inclusive(self):
        assert covers([(d(5), d(10))], d(5)) is True

    def test_end_is_exclusive(self):
        assert covers([(d(5), d(10))], d(10)) is False

    def test_inside(self):
        assert covers([(d(5), d(10))], d(7)) is True

    def test_in_a_gap(self):
        assert covers([(d(1), d(3)), (d(8), d(10))], d(5)) is False

    def test_empty(self):
        assert covers([], d(5)) is False


class TestLastEndBefore:
    def test_returns_the_latest_end(self):
        merged = merge_intervals([(d(1), d(5)), (d(10), d(14))])
        assert last_end_before(merged, d(20)) == d(14)

    def test_clips_an_interval_still_running(self):
        """A home occupied on the as-of date has zero idle days, never negative."""
        merged = [(d(1), d(30))]
        assert last_end_before(merged, d(15)) == d(15)

    def test_ignores_intervals_starting_at_or_after_the_moment(self):
        merged = merge_intervals([(d(1), d(5)), (d(20), d(25))])
        assert last_end_before(merged, d(20)) == d(5)

    def test_none_when_never_occupied(self):
        assert last_end_before([], d(10)) is None

    def test_none_when_all_intervals_are_later(self):
        assert last_end_before([(d(20), d(25))], d(10)) is None


class TestOverlapDays:
    def test_partial_overlap(self):
        assert overlap_days(d(1), d(10), d(5), d(20)) == 5

    def test_no_overlap(self):
        assert overlap_days(d(1), d(5), d(10), d(20)) == 0

    def test_touching_is_not_overlap(self):
        assert overlap_days(d(1), d(5), d(5), d(9)) == 0

    def test_containment(self):
        assert overlap_days(d(1), d(20), d(5), d(9)) == 4
