"""Reconciliation against the source extracts.

The claims this product makes about foster homes rest on one assumption:
``n_days_active`` counts days on which a home had at least one child placed,
deduplicating concurrent placements. That is not stated anywhere in the data
dictionary - it was inferred - so it is verified here against all 6,063 homes
rather than taken on faith.

These tests read the real CSVs. They are the slowest in the suite and the ones
most worth keeping.
"""

from datetime import timedelta

import pytest

from etl.build_db import validate_sources
from etl.config import AS_OF, WINDOW_START
from etl.intervals import days_in_window, merge_intervals
from etl.loaders import foster_home_placements, load_children, load_placements, load_providers


@pytest.fixture(scope="module")
def providers():
    return load_providers()


@pytest.fixture(scope="module")
def children():
    return load_children()


@pytest.fixture(scope="module")
def placements():
    return load_placements()


@pytest.fixture(scope="module")
def foster(placements):
    return foster_home_placements(placements)


@pytest.fixture(scope="module")
def merged_by_provider(foster):
    return {
        int(provider_id): merge_intervals(
            zip(group["placement_start_date"], group["placement_end_date"], strict=False)
        )
        for provider_id, group in foster.groupby("id_provider")
    }


def day_difference(later, earlier):
    """Element-wise day count between two columns of ``datetime.date``.

    The loaders deliberately return ``date`` rather than pandas timestamps, so
    the columns hold Python objects and the ``.dt`` accessor is unavailable.
    """
    return [(end - start).days for end, start in zip(later, earlier, strict=False)]


def observable_days(providers):
    """Licensed days inside the observation window, per home."""
    return [
        (min(end, AS_OF) - max(start, WINDOW_START)).days
        for start, end in zip(providers["license_start_date"], providers["license_end_date"], strict=False)
    ]


class TestSourceIntegrity:
    def test_production_cross_source_validation_accepts_the_extract(
        self, providers, children, placements, foster
    ):
        validate_sources(providers, children, placements, foster)

    def test_production_validation_rejects_an_unknown_child(
        self, providers, children, placements, foster
    ):
        broken = placements.copy()
        broken.loc[broken.index[0], "id_child"] = int(children["id_child"].max()) + 1
        with pytest.raises(ValueError, match="absent from child_level"):
            validate_sources(providers, children, broken, foster)

    def test_production_validation_rejects_provider_county_drift(
        self, providers, children, placements, foster
    ):
        broken_foster = foster.copy()
        broken_foster.loc[broken_foster.index[0], "placement_county"] = "Not the provider county"
        with pytest.raises(ValueError, match="disagree with provider_level"):
            validate_sources(providers, children, placements, broken_foster)

    def test_production_validation_rejects_active_day_drift(
        self, providers, children, placements, foster
    ):
        broken_providers = providers.copy()
        broken_providers.loc[broken_providers.index[0], "n_days_active"] += 1
        with pytest.raises(ValueError, match="n_days_active"):
            validate_sources(broken_providers, children, placements, foster)

    def test_placement_length_equals_the_date_difference(self, placements):
        computed = day_difference(
            placements["placement_end_date"], placements["placement_start_date"]
        )
        assert computed == placements["placement_length"].tolist()

    def test_licensed_days_equals_the_license_span(self, providers):
        computed = day_difference(providers["license_end_date"], providers["license_start_date"])
        assert computed == providers["n_days_licensed"].tolist()

    def test_placements_stay_inside_the_stated_window(self, placements):
        assert placements["placement_start_date"].min() >= WINDOW_START
        assert placements["placement_end_date"].max() <= AS_OF

    def test_age_preferences_are_well_ordered(self, providers):
        assert (providers["min_age"] <= providers["max_age"]).all()


class TestActiveDaysDefinition:
    def test_union_of_placements_reproduces_n_days_active_exactly(
        self, providers, merged_by_provider
    ):
        """The central assumption of the whole product, checked on every home."""
        mismatches = []
        for record in providers.itertuples(index=False):
            merged = merged_by_provider.get(int(record.id_provider), [])
            computed = days_in_window(merged, WINDOW_START, AS_OF)
            if computed != record.n_days_active:
                mismatches.append((record.id_provider, computed, record.n_days_active))
        assert not mismatches, f"{len(mismatches)} home(s) disagree, e.g. {mismatches[:3]}"

    def test_summing_placement_lengths_would_have_been_wrong(self, foster, providers):
        """Guards the reasoning, not just the result.

        If summing lengths matched too, the union logic would be untested by
        the assertion above. It does not: most homes host children concurrently.
        """
        summed = foster.groupby("id_provider")["placement_length"].sum()
        joined = providers.set_index("id_provider").join(summed)
        differing = (joined["placement_length"] != joined["n_days_active"]).sum()
        assert differing > len(providers) * 0.5


class TestScopeRules:
    def test_every_foster_home_placement_has_a_known_provider(self, foster, providers):
        known = set(providers["id_provider"])
        assert set(foster["id_provider"].astype(int)) <= known

    def test_kinship_placements_carry_no_provider(self, placements):
        kin = placements[placements["resource_type_on_this_placement"] == "kin"]
        assert kin["id_provider"].isna().all()

    def test_congregate_providers_are_absent_from_the_licensed_extract(self, placements, providers):
        """Justifies excluding `nonfamily` rather than folding it into home counts."""
        congregate = placements[placements["resource_type_on_this_placement"] == "nonfamily"]
        ids = set(congregate["id_provider"].dropna().astype(int))
        assert ids and not (ids & set(providers["id_provider"]))

    def test_foster_home_placements_sit_in_the_provider_county(self, foster, providers):
        counties = providers.set_index("id_provider")["county_provider"]
        mapped = foster["id_provider"].astype(int).map(counties)
        assert (mapped == foster["placement_county"]).all()


class TestOpenPlacementEncoding:
    def test_children_in_care_have_a_placement_running_to_the_extract_end(
        self, children, placements
    ):
        """An ongoing placement is right-censored at the as-of date, not null."""
        in_care = set(children.loc[children["in_care"], "id_child"])
        running = set(placements.loc[placements["placement_end_date"] == AS_OF, "id_child"])
        assert in_care == running

    def test_discharged_children_end_on_their_discharge_date(self, children, placements):
        last = placements.sort_values("placement_index").groupby("id_child").tail(1)
        joined = last.merge(children[["id_child", "discharge_date"]], on="id_child")
        discharged = joined[joined["discharge_date"].notna()]
        assert (discharged["placement_end_date"] == discharged["discharge_date"]).all()


class TestUtilizationDenominator:
    def test_most_licenses_extend_beyond_the_observation_window(self, providers):
        """The reason utilization cannot use n_days_licensed directly."""
        outside = (providers["license_start_date"] < WINDOW_START) | (
            providers["license_end_date"] > AS_OF
        )
        assert outside.mean() > 0.5

    def test_no_home_is_active_for_longer_than_it_was_observably_licensed(self, providers):
        observable = observable_days(providers)
        assert all(
            active <= days for active, days in zip(providers["n_days_active"], observable, strict=False)
        )

    def test_the_clipped_denominator_changes_the_answer_materially(self, providers):
        observable = observable_days(providers)
        understated = sum(
            (active / days) - (active / total) > 0.10
            for active, days, total in zip(
                providers["n_days_active"], observable, providers["n_days_licensed"], strict=False
            )
        )
        assert understated > 500


class TestClosureIsNotPredictable:
    def test_each_home_has_exactly_one_license_period(self, providers):
        """Why the product triages rather than scoring risk.

        With one row per home there is no renewal event to learn from, and the
        expiry date of an open license is already recorded - so "will this home
        close" is a lookup, not a prediction.
        """
        assert not providers["id_provider"].duplicated().any()

    def test_expiry_within_a_year_is_fully_determined_by_the_license_end_date(self, providers):
        horizon = AS_OF - timedelta(days=365)
        open_at_horizon = providers[
            (providers["license_start_date"] <= horizon) & (providers["license_end_date"] > horizon)
        ]
        closed = open_at_horizon["license_end_date"] <= AS_OF
        recomputed = open_at_horizon["license_end_date"] <= horizon + timedelta(days=365)
        assert (closed == recomputed).all()
