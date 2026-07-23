"""Derived measures: utilization denominators, engagement, and triage rules."""

from datetime import date, timedelta

import pandas as pd
import pytest

from etl.build_db import build_providers
from etl.config import AS_OF, WINDOW_START
from etl.intervals import merge_intervals
from etl.metrics import (
    EngagementSignal,
    accepts_age,
    engagement,
    month_end,
    month_starts,
    observable_license_days,
    safe_ratio,
    triage_open_home,
)


class TestObservableLicenseDays:
    def test_license_fully_inside_the_window(self):
        assert observable_license_days(date(2023, 1, 1), date(2023, 12, 31)) == 364

    def test_license_starting_before_the_window_is_clipped(self):
        """The half of a license we cannot see must not count against the home."""
        days = observable_license_days(date(2021, 1, 1), date(2023, 1, 1))
        assert days == (date(2023, 1, 1) - WINDOW_START).days

    def test_license_ending_after_the_window_is_clipped(self):
        days = observable_license_days(date(2026, 1, 1), date(2027, 6, 1))
        assert days == (AS_OF - date(2026, 1, 1)).days

    def test_license_spanning_the_whole_window(self):
        assert observable_license_days(date(2020, 1, 1), date(2030, 1, 1)) == (AS_OF - WINDOW_START).days

    def test_license_entirely_outside_the_window(self):
        assert observable_license_days(date(2019, 1, 1), date(2020, 1, 1)) == 0


class TestSafeRatio:
    def test_normal_division(self):
        assert safe_ratio(1, 4) == 0.25

    @pytest.mark.parametrize("denominator", [0, 0.0, None])
    def test_zero_or_missing_denominator_returns_none(self, denominator):
        assert safe_ratio(10, denominator) is None


class TestEngagement:
    def test_continuously_occupied_home(self):
        merged = merge_intervals([(WINDOW_START, AS_OF)])
        signal = engagement(merged)
        assert signal.recent == pytest.approx(1.0)
        assert signal.occupied_now is True
        assert signal.days_idle == 0
        assert signal.is_disengaged is False
        assert signal.label == "Currently placed"

    def test_home_that_stopped_a_year_ago(self):
        end = AS_OF - timedelta(days=365)
        signal = engagement(merge_intervals([(end - timedelta(days=200), end)]))
        assert signal.recent == 0.0
        assert signal.occupied_now is False
        assert signal.days_idle == 365
        assert signal.is_disengaged is True
        assert signal.label == "Vacant 6+ months"

    def test_never_occupied_home(self):
        signal = engagement([])
        assert signal.recent == 0.0
        assert signal.days_idle is None
        assert signal.label == "Never placed"

    def test_decline_is_detected(self):
        """Fully occupied for the earlier window, empty for the recent one."""
        merged = merge_intervals([(AS_OF - timedelta(days=360), AS_OF - timedelta(days=180))])
        signal = engagement(merged)
        assert signal.recent == 0.0
        assert signal.previous == pytest.approx(1.0)
        assert signal.change == pytest.approx(-1.0)
        assert signal.is_declining is True

    def test_growth_is_not_flagged(self):
        merged = merge_intervals([(AS_OF - timedelta(days=180), AS_OF)])
        signal = engagement(merged)
        assert signal.change > 0
        assert signal.is_declining is False
        assert signal.needs_attention is False

    def test_a_home_with_no_prior_window_reports_no_trend(self):
        """A home first observed inside the recent window has no baseline to fall from."""
        signal = engagement([], as_of=WINDOW_START + timedelta(days=30), horizon_start=WINDOW_START)
        assert signal.change == 0.0
        assert signal.is_declining is False

    def test_occupied_on_the_day_before_as_of_counts_as_occupied(self):
        """Placements running at the extract end are stored with end == as-of."""
        merged = merge_intervals([(AS_OF - timedelta(days=10), AS_OF)])
        assert engagement(merged).occupied_now is True

    def test_new_home_is_measured_only_while_it_was_licensed(self):
        """A newly licensed, continuously occupied home must not look disengaged."""
        license_start = AS_OF - timedelta(days=30)
        providers = pd.DataFrame(
            [
                {
                    "id_provider": 1,
                    "license_start_date": license_start,
                    "license_end_date": AS_OF + timedelta(days=365),
                    "county_provider": "Adams",
                    "n_days_licensed": 395,
                    "n_days_active": 30,
                    "min_age": 0,
                    "max_age": 17,
                }
            ]
        )
        foster = pd.DataFrame(
            [
                {
                    "id_provider": 1,
                    "id_child": 10,
                    "placement_start_date": license_start,
                    "placement_end_date": AS_OF,
                }
            ]
        )

        row = build_providers(providers, foster).iloc[0]

        assert row["engagement_recent"] == pytest.approx(1.0)
        assert row["engagement_previous"] == pytest.approx(1.0)
        assert row["engagement_change"] == pytest.approx(0.0)
        assert row["triage_tier"] == "Routine"


def signal(recent: float, change: float, occupied: bool, idle: int | None) -> EngagementSignal:
    return EngagementSignal(
        recent=recent, previous=recent - change, change=change, occupied_now=occupied, days_idle=idle
    )


class TestTriage:
    def test_expiring_soon_and_quiet_is_act_now(self):
        result = triage_open_home(20, signal(0.0, -0.8, False, 200), 0, 17, 0)
        assert result.tier == "Act now"
        assert any("expires in 20 days" in reason for reason in result.reasons)

    def test_quiet_but_not_expiring_is_reach_out(self):
        assert triage_open_home(300, signal(0.1, -0.5, False, 200), 0, 17, 0).tier == "Reach out"

    def test_engaged_and_expiring_soon_is_confirm(self):
        assert triage_open_home(30, signal(1.0, 0.0, True, 0), 0, 17, 2).tier == "Confirm renewal"

    def test_engaged_with_time_is_routine(self):
        assert triage_open_home(300, signal(1.0, 0.0, True, 0), 0, 17, 1).tier == "Routine"

    def test_declining_home_is_flagged_even_while_occupied(self):
        """A home still hosting a child but halving its intake is disengaging."""
        assert triage_open_home(30, signal(0.5, -0.45, True, 0), 0, 17, 1).tier == "Act now"

    def test_boundary_at_ninety_days_is_inclusive(self):
        assert triage_open_home(90, signal(0.0, 0.0, False, 400), 0, 17, 0).tier == "Act now"
        assert triage_open_home(91, signal(0.0, 0.0, False, 400), 0, 17, 0).tier == "Reach out"

    def test_disengagement_boundary(self):
        """0.25 is the threshold; a home exactly at it is not disengaged."""
        assert triage_open_home(300, signal(0.25, 0.0, True, 0), 0, 17, 1).tier == "Routine"
        assert triage_open_home(300, signal(0.24, 0.0, True, 0), 0, 17, 1).tier == "Reach out"


class TestReasons:
    def test_expiry_today_reads_naturally(self):
        reasons = triage_open_home(0, signal(0.0, -0.9, False, 200), 0, 17, 0).reasons
        assert reasons[0] == "License expires today"

    def test_never_placed_is_stated_plainly(self):
        reasons = triage_open_home(10, signal(0.0, 0.0, False, None), 0, 17, 0).reasons
        assert "Has never taken a placement" in reasons

    def test_narrow_age_band_is_surfaced(self):
        reasons = triage_open_home(10, signal(1.0, 0.0, True, 0), 2, 5, 1).reasons
        assert any("narrow age range" in reason for reason in reasons)

    def test_wide_age_band_is_not_surfaced(self):
        reasons = triage_open_home(10, signal(1.0, 0.0, True, 0), 0, 17, 1).reasons
        assert not any("narrow age range" in reason for reason in reasons)

    def test_child_count_is_singular_when_one(self):
        reasons = triage_open_home(10, signal(1.0, 0.0, True, 0), 0, 17, 1).reasons
        assert "Currently caring for 1 child" in reasons

    def test_child_count_is_plural_when_several(self):
        reasons = triage_open_home(10, signal(1.0, 0.0, True, 0), 0, 17, 3).reasons
        assert "Currently caring for 3 children" in reasons

    def test_every_reason_is_a_complete_sentence_fragment(self):
        reasons = triage_open_home(5, signal(0.05, -0.7, False, 120), 1, 4, 0).reasons
        assert reasons
        assert all(reason and reason[0].isupper() for reason in reasons)


class TestCalendarHelpers:
    def test_month_starts_is_inclusive_of_both_ends(self):
        months = month_starts(date(2024, 1, 15), date(2024, 3, 2))
        assert months == [date(2024, 1, 1), date(2024, 2, 1), date(2024, 3, 1)]

    def test_month_end_rolls_the_year(self):
        assert month_end(date(2024, 12, 1)) == date(2025, 1, 1)

    def test_month_end_handles_february_in_a_leap_year(self):
        assert month_end(date(2024, 2, 1)) == date(2024, 3, 1)

    @pytest.mark.parametrize(
        ("low", "high", "age", "expected"),
        [(0, 17, 0, True), (0, 17, 17, True), (5, 10, 4, False), (5, 10, 11, False), (5, 5, 5, True)],
    )
    def test_accepts_age_boundaries(self, low, high, age, expected):
        assert accepts_age(low, high, age) is expected
