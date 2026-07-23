"""Loader guard rails.

Loading is where a bad refresh should stop. These tests write deliberately
broken CSVs and assert the loader refuses them, rather than silently producing
nulls that would show up later as understated capacity.
"""

from datetime import date

import pytest

from etl.loaders import load_children, load_placements, load_providers

PROVIDER_HEADER = (
    "id_provider,license_start_date,license_end_date,county_provider,"
    "n_days_licensed,n_days_active,min_age,max_age"
)
CHILD_HEADER = (
    "id_child,removal_date,discharge_date,age_at_removal,most_recent_age,removal_county"
)
PLACEMENT_HEADER = (
    "id_child,placement_start_date,placement_end_date,resource_type_on_this_placement,"
    "placement_index,removal_county,placement_county,id_provider,placement_length"
)


def write(tmp_path, name: str, *lines: str):
    path = tmp_path / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


class TestProviderLoading:
    def test_two_digit_years_resolve_to_this_century(self, tmp_path):
        path = write(tmp_path, "p.csv", PROVIDER_HEADER, "1,7/7/21,8/3/25,Adams,1488,945,0,13")
        row = load_providers(path).iloc[0]
        assert row["license_start_date"] == date(2021, 7, 7)
        assert row["license_end_date"] == date(2025, 8, 3)

    def test_single_digit_month_and_day_parse(self, tmp_path):
        path = write(tmp_path, "p.csv", PROVIDER_HEADER, "1,1/1/22,2/5/26,Adams,1496,900,0,13")
        assert load_providers(path).iloc[0]["license_start_date"] == date(2022, 1, 1)

    def test_county_whitespace_is_trimmed(self, tmp_path):
        path = write(tmp_path, "p.csv", PROVIDER_HEADER, "1,1/1/22,2/5/26,  Adams ,1496,900,0,13")
        assert load_providers(path).iloc[0]["county_provider"] == "Adams"

    def test_unparseable_date_raises_rather_than_becoming_null(self, tmp_path):
        path = write(tmp_path, "p.csv", PROVIDER_HEADER, "1,2021-07-07,8/3/25,Adams,1488,945,0,13")
        with pytest.raises(ValueError, match="do not match"):
            load_providers(path)

    def test_duplicate_provider_ids_are_rejected(self, tmp_path):
        path = write(
            tmp_path, "p.csv", PROVIDER_HEADER,
            "1,1/1/22,2/5/26,Adams,1496,900,0,13",
            "1,1/1/22,2/5/26,Adams,1496,900,0,13",
        )
        with pytest.raises(ValueError, match="not unique"):
            load_providers(path)

    def test_provider_ids_are_canonicalized_before_uniqueness(self, tmp_path):
        path = write(
            tmp_path,
            "p.csv",
            PROVIDER_HEADER,
            "01,1/1/22,2/5/26,Adams,1496,900,0,13",
            "1,1/1/22,2/5/26,Adams,1496,900,0,13",
        )
        with pytest.raises(ValueError, match="not unique"):
            load_providers(path)

    @pytest.mark.parametrize("identifier", ["1.0", "1e3", "+1", "", "null"])
    def test_noncanonical_provider_ids_are_rejected(self, tmp_path, identifier):
        path = write(
            tmp_path,
            "p.csv",
            PROVIDER_HEADER,
            f"{identifier},1/1/22,2/5/26,Adams,1496,900,0,13",
        )
        with pytest.raises(ValueError, match="id_provider"):
            load_providers(path)

    def test_a_license_ending_before_it_starts_is_rejected(self, tmp_path):
        path = write(tmp_path, "p.csv", PROVIDER_HEADER, "1,2/5/26,1/1/22,Adams,-1496,900,0,13")
        with pytest.raises(ValueError, match="end on or before"):
            load_providers(path)

    def test_stated_license_days_must_match_the_date_span(self, tmp_path):
        path = write(
            tmp_path,
            "p.csv",
            PROVIDER_HEADER,
            "1,1/1/22,2/5/26,Adams,1495,900,0,13",
        )
        with pytest.raises(ValueError, match="n_days_licensed"):
            load_providers(path)

    def test_age_preference_must_be_ordered(self, tmp_path):
        path = write(
            tmp_path,
            "p.csv",
            PROVIDER_HEADER,
            "1,1/1/22,2/5/26,Adams,1496,900,14,13",
        )
        with pytest.raises(ValueError, match="min_age above max_age"):
            load_providers(path)

    def test_only_literal_na_is_treated_as_missing(self, tmp_path):
        path = write(
            tmp_path,
            "p.csv",
            PROVIDER_HEADER,
            "1,1/1/22,2/5/26,null,1496,900,0,13",
        )
        assert load_providers(path).iloc[0]["county_provider"] == "null"

    def test_a_missing_column_names_itself(self, tmp_path):
        path = write(tmp_path, "p.csv", "id_provider,license_start_date", "1,1/1/22")
        with pytest.raises(ValueError, match="missing expected column"):
            load_providers(path)


class TestChildLoading:
    def test_na_discharge_means_still_in_care(self, tmp_path):
        path = write(tmp_path, "c.csv", CHILD_HEADER, "1,11/1/23,NA,7,7,DuPage")
        row = load_children(path).iloc[0]
        assert row["discharge_date"] is None or row["discharge_date"] != row["discharge_date"]
        assert row["in_care"]

    def test_a_discharge_date_means_not_in_care(self, tmp_path):
        path = write(tmp_path, "c.csv", CHILD_HEADER, "1,11/1/23,9/3/24,7,7,DuPage")
        assert not load_children(path).iloc[0]["in_care"]

    def test_missing_ages_survive_as_nullable_integers(self, tmp_path):
        """Six real children have no age; dropping or zero-filling them would distort the age gap."""
        path = write(tmp_path, "c.csv", CHILD_HEADER, "1,11/1/23,NA,NA,NA,DuPage")
        frame = load_children(path)
        assert frame["age_at_removal"].isna().all()
        assert str(frame["age_at_removal"].dtype) == "Int64"

    def test_a_missing_removal_date_is_rejected(self, tmp_path):
        path = write(tmp_path, "c.csv", CHILD_HEADER, "1,NA,9/3/24,7,7,DuPage")
        with pytest.raises(ValueError, match="missing values in a required date column"):
            load_children(path)

    def test_duplicate_child_ids_are_rejected(self, tmp_path):
        path = write(
            tmp_path, "c.csv", CHILD_HEADER,
            "1,11/1/23,NA,7,7,DuPage", "1,11/1/23,NA,7,7,DuPage",
        )
        with pytest.raises(ValueError, match="not unique"):
            load_children(path)

    def test_fractional_child_id_is_rejected(self, tmp_path):
        path = write(tmp_path, "c.csv", CHILD_HEADER, "1.5,11/1/23,NA,7,7,DuPage")
        with pytest.raises(ValueError, match="id_child"):
            load_children(path)

    def test_discharge_cannot_precede_removal(self, tmp_path):
        path = write(tmp_path, "c.csv", CHILD_HEADER, "1,11/1/23,10/31/23,7,7,DuPage")
        with pytest.raises(ValueError, match="on or before removal"):
            load_children(path)


class TestPlacementLoading:
    def test_kin_rows_keep_a_null_provider(self, tmp_path):
        path = write(
            tmp_path, "pl.csv", PLACEMENT_HEADER,
            "1,11/1/23,8/8/24,kin,1,DuPage,Woodford,NA,281",
        )
        assert load_placements(path).iloc[0]["id_provider"] is not None  # pd.NA, not None
        assert load_placements(path)["id_provider"].isna().all()

    def test_zero_length_placements_are_rejected(self, tmp_path):
        path = write(
            tmp_path, "pl.csv", PLACEMENT_HEADER,
            "1,11/1/23,11/1/23,foster_home,1,DuPage,Woodford,500001,0",
        )
        with pytest.raises(ValueError, match="end on or before"):
            load_placements(path)

    def test_provider_ids_load_as_integers_not_floats(self, tmp_path):
        """A float id would render as 500001.0 and break every join and label."""
        path = write(
            tmp_path, "pl.csv", PLACEMENT_HEADER,
            "1,11/1/23,8/8/24,foster_home,1,DuPage,Woodford,500001,281",
            "2,11/1/23,8/8/24,kin,1,DuPage,Woodford,NA,281",
        )
        frame = load_placements(path)
        assert str(frame["id_provider"].dtype) == "Int64"
        assert frame["id_provider"].dropna().iloc[0] == 500001

    def test_stated_placement_length_must_match_the_date_span(self, tmp_path):
        path = write(
            tmp_path,
            "pl.csv",
            PLACEMENT_HEADER,
            "1,11/1/23,8/8/24,foster_home,1,DuPage,Woodford,500001,280",
        )
        with pytest.raises(ValueError, match="placement_length"):
            load_placements(path)

    def test_unknown_resource_type_is_rejected(self, tmp_path):
        path = write(
            tmp_path,
            "pl.csv",
            PLACEMENT_HEADER,
            "1,11/1/23,8/8/24,boarding_school,1,DuPage,Woodford,500001,281",
        )
        with pytest.raises(ValueError, match="unsupported resource type"):
            load_placements(path)

    def test_kin_placement_cannot_carry_a_provider_id(self, tmp_path):
        path = write(
            tmp_path,
            "pl.csv",
            PLACEMENT_HEADER,
            "1,11/1/23,8/8/24,kin,1,DuPage,Woodford,500001,281",
        )
        with pytest.raises(ValueError, match="kin placement"):
            load_placements(path)

    def test_duplicate_child_episode_is_rejected(self, tmp_path):
        path = write(
            tmp_path,
            "pl.csv",
            PLACEMENT_HEADER,
            "1,11/1/23,8/8/24,kin,1,DuPage,Woodford,NA,281",
            "1,8/8/24,9/1/24,kin,1,DuPage,Woodford,NA,24",
        )
        with pytest.raises(ValueError, match="duplicate"):
            load_placements(path)
