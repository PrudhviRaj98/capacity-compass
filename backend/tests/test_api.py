"""API behavior, exercised against the real read model."""

import pytest
from fastapi.testclient import TestClient

CONTENT_TYPE = "application/json"


class TestHealth:
    def test_reports_ok_with_a_row_count(self, client: TestClient):
        body = client.get("/health").json()
        assert body["status"] == "ok"
        assert body["providers"] > 0

    def test_missing_read_model_is_a_path_free_503(self, client: TestClient, tmp_path):
        from app.db import PUBLIC_UNAVAILABLE_MESSAGE
        from app.settings import get_settings

        settings = get_settings()
        original = settings.database_path
        missing = tmp_path / "sentinel-private-path" / "capacity.db"
        settings.database_path = missing
        try:
            response = client.get("/health")
        finally:
            settings.database_path = original

        assert response.status_code == 503
        assert response.json() == {
            "status": "degraded",
            "detail": PUBLIC_UNAVAILABLE_MESSAGE,
        }
        assert str(missing) not in response.text

    def test_startup_fails_when_the_read_model_is_missing(self, tmp_path):
        from app.db import PUBLIC_UNAVAILABLE_MESSAGE
        from app.main import app
        from app.settings import get_settings

        settings = get_settings()
        original = settings.database_path
        settings.database_path = tmp_path / "does-not-exist.db"
        try:
            with (
                pytest.raises(RuntimeError, match=PUBLIC_UNAVAILABLE_MESSAGE),
                TestClient(app),
            ):
                pass
        finally:
            settings.database_path = original


class TestMeta:
    def test_returns_the_extract_boundaries(self, client: TestClient):
        body = client.get("/api/meta").json()
        assert body["as_of_date"] == "2026-07-01"
        assert body["window_start"] == "2022-01-01"
        assert body["source_providers"] == 6063
        assert body["foster_home_placements"] < body["source_placements"]


class TestOverview:
    @pytest.fixture(scope="class")
    @classmethod
    def body(cls, client: TestClient):
        return client.get("/api/overview").json()

    def test_headline_counts_are_internally_consistent(self, body):
        assert body["net_change_12m"] == body["new_licenses_12m"] - body["exits_12m"]
        assert body["homes_occupied_now"] <= body["open_homes"]

    def test_triage_counts_add_up_to_the_open_homes(self, body):
        assert sum(body["triage_counts"].values()) == body["open_homes"]

    def test_expiry_schedule_accounts_for_every_open_home(self, body):
        assert sum(bucket["homes"] for bucket in body["expiry_schedule"]) == body["open_homes"]

    def test_trend_is_monthly_and_ordered(self, body):
        months = [point["month"] for point in body["trend"]]
        assert months == sorted(months)
        assert len(months) == len(set(months))

    def test_the_final_trend_point_matches_the_open_home_count(self, body):
        assert body["trend"][-1]["active_homes"] == body["open_homes"]

    def test_peak_is_the_maximum_of_the_trend(self, body):
        assert body["peak_homes"] == max(point["active_homes"] for point in body["trend"])

    def test_winddown_contrasts_two_cohorts(self, body):
        cohorts = {row["cohort"]: row for row in body["winddown"]}
        assert set(cohorts) == {"License ended", "License still open"}
        assert cohorts["License ended"]["change"] < 0
        assert cohorts["License still open"]["change"] > 0


class TestCounties:
    def test_lists_counties_without_the_statewide_row(self, client: TestClient):
        names = [county["name"] for county in client.get("/api/counties").json()]
        assert "Illinois" not in names
        assert len(names) == len(set(names))

    def test_default_ordering_is_by_children_descending(self, client: TestClient):
        counts = [county["children_in_care"] for county in client.get("/api/counties").json()]
        assert counts == sorted(counts, reverse=True)

    def test_ascending_order_is_honored(self, client: TestClient):
        body = client.get("/api/counties?sort=open_homes&order=asc").json()
        homes = [county["open_homes"] for county in body]
        assert homes == sorted(homes)

    def test_min_children_filters(self, client: TestClient):
        body = client.get("/api/counties?min_children=100").json()
        assert body and all(county["children_in_care"] >= 100 for county in body)

    def test_detail_includes_flow_in_both_directions(self, client: TestClient):
        body = client.get("/api/counties/Cook").json()
        assert body["summary"]["name"] == "Cook"
        assert body["sends_children_to"] and body["receives_children_from"]
        assert body["age_gap"][0]["age"] == 0
        assert len(body["age_gap"]) == 18

    def test_flow_shares_sum_to_at_most_one(self, client: TestClient):
        body = client.get("/api/counties/Cook?flow_limit=50").json()
        assert sum(row["share"] for row in body["sends_children_to"]) <= 1.0001

    def test_unknown_county_is_404(self, client: TestClient):
        assert client.get("/api/counties/Atlantis").status_code == 404

    def test_county_name_with_a_space_resolves(self, client: TestClient):
        assert client.get("/api/counties/Rock%20Island").status_code == 200

    @pytest.mark.parametrize("sort", ["name; DROP TABLE provider", "1=1", "unknown_column"])
    def test_unsupported_sort_columns_are_rejected(self, client: TestClient, sort):
        assert client.get("/api/counties", params={"sort": sort}).status_code == 422


class TestProviders:
    def test_defaults_to_open_homes_only(self, client: TestClient):
        body = client.get("/api/providers?limit=50").json()
        assert all(item["triage_tier"] is not None for item in body["items"])

    def test_act_now_homes_are_returned_first_by_default(self, client: TestClient):
        body = client.get("/api/providers?limit=20").json()
        assert body["items"][0]["triage_tier"] == "Act now"

    def test_tier_filter(self, client: TestClient):
        body = client.get("/api/providers", params={"tier": "Reach out", "limit": 30}).json()
        assert body["items"] and all(item["triage_tier"] == "Reach out" for item in body["items"])

    def test_county_filter(self, client: TestClient):
        body = client.get("/api/providers", params={"county": "Cook", "limit": 30}).json()
        assert body["items"] and all(item["county"] == "Cook" for item in body["items"])

    def test_expiring_within_filter(self, client: TestClient):
        body = client.get("/api/providers", params={"expiring_within": 30, "limit": 50}).json()
        assert all(item["days_to_expiry"] <= 30 for item in body["items"])

    def test_declining_only_filter(self, client: TestClient):
        body = client.get("/api/providers", params={"declining_only": True, "limit": 50}).json()
        assert body["items"] and all(item["engagement_change"] < 0 for item in body["items"])

    def test_accepts_age_filter(self, client: TestClient):
        body = client.get("/api/providers", params={"accepts_age": 16, "limit": 50}).json()
        assert all(item["min_age"] <= 16 <= item["max_age"] for item in body["items"])

    def test_closed_homes_have_no_tier_and_no_expiry(self, client: TestClient):
        body = client.get("/api/providers", params={"status": "closed", "limit": 20}).json()
        assert body["items"]
        assert all(item["triage_tier"] is None for item in body["items"])
        assert all(item["days_to_expiry"] is None for item in body["items"])

    def test_pagination_does_not_repeat_rows(self, client: TestClient):
        first = client.get("/api/providers?limit=25&offset=0").json()
        second = client.get("/api/providers?limit=25&offset=25").json()
        assert first["total"] == second["total"]
        assert not {item["id_provider"] for item in first["items"]} & {
            item["id_provider"] for item in second["items"]
        }

    def test_offset_beyond_the_end_returns_an_empty_page_not_an_error(self, client: TestClient):
        body = client.get("/api/providers?offset=100000").json()
        assert body["items"] == []

    def test_page_size_is_capped(self, client: TestClient):
        body = client.get("/api/providers?limit=999").json()
        assert body["limit"] <= 200

    def test_reasons_are_a_decoded_list(self, client: TestClient):
        item = client.get("/api/providers?limit=1").json()["items"][0]
        assert isinstance(item["triage_reasons"], list)
        assert all(isinstance(reason, str) for reason in item["triage_reasons"])

    def test_search_matches_on_id_prefix(self, client: TestClient):
        body = client.get("/api/providers", params={"search": "5000", "status": "all"}).json()
        assert body["items"] and all(str(i["id_provider"]).startswith("5000") for i in body["items"])

    def test_non_numeric_search_is_rejected(self, client: TestClient):
        assert client.get("/api/providers", params={"search": "'; DROP--"}).status_code == 422

    def test_single_home_lookup(self, client: TestClient):
        body = client.get("/api/providers/500001").json()
        assert body["id_provider"] == 500001

    def test_unknown_home_is_404(self, client: TestClient):
        assert client.get("/api/providers/1").status_code == 404

    @pytest.mark.parametrize(
        "params",
        [
            {"limit": 0},
            {"limit": -5},
            {"offset": -1},
            {"status": "bogus"},
            {"tier": "Not a tier"},
            {"order": "sideways"},
            {"max_engagement": 5},
            {"accepts_age": 99},
            {"sort": "county; DELETE FROM provider"},
        ],
    )
    def test_invalid_parameters_are_rejected(self, client: TestClient, params):
        assert client.get("/api/providers", params=params).status_code == 422


class TestRecruitment:
    @pytest.fixture(scope="class")
    @classmethod
    def body(cls, client: TestClient):
        return client.get("/api/recruitment?limit=40").json()

    def test_statewide_age_gap_covers_every_planning_age(self, body):
        assert [row["age"] for row in body["statewide_age_gap"]] == list(range(18))

    def test_teens_are_harder_to_place_than_infants(self, body):
        by_age = {row["age"]: row for row in body["statewide_age_gap"]}
        assert by_age[17]["children_per_home"] > by_age[0]["children_per_home"]

    def test_targets_are_ranked_by_homes_needed(self, body):
        needed = [target["homes_needed"] for target in body["targets"]]
        assert needed == sorted(needed, reverse=True)

    def test_every_band_has_a_benchmark(self, body):
        assert set(body["benchmark_children_per_home"]) == {"Ages 0-5", "Ages 6-12", "Ages 13-17"}
        assert all(value > 0 for value in body["benchmark_children_per_home"].values())

    def test_min_children_excludes_small_cells(self, client: TestClient):
        body = client.get("/api/recruitment", params={"min_children": 200}).json()
        assert all(target["children_in_care"] >= 200 for target in body["targets"])

    def test_limit_is_bounded(self, client: TestClient):
        assert client.get("/api/recruitment?limit=99999").status_code == 422


class TestSecurityPosture:
    def test_browser_security_headers_cover_api_responses(self, client: TestClient):
        headers = client.get("/api/meta").headers
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["x-frame-options"] == "DENY"
        assert headers["referrer-policy"] == "no-referrer"
        assert "frame-ancestors 'none'" in headers["content-security-policy"]

    def test_the_connection_refuses_writes(self, client: TestClient):
        """mode=ro is enforced by the driver, not by convention."""
        import sqlite3

        from app.db import connect
        from app.settings import get_settings

        connection = connect(get_settings().database_path)
        try:
            with pytest.raises(sqlite3.OperationalError):
                connection.execute("DELETE FROM provider")
        finally:
            connection.close()

    def test_only_get_is_allowed(self, client: TestClient):
        assert client.post("/api/providers").status_code == 405
        assert client.delete("/api/counties/Cook").status_code == 405

    def test_error_responses_do_not_leak_sql(self, client: TestClient):
        body = client.get("/api/providers", params={"sort": "bogus"}).json()
        assert "SELECT" not in str(body).upper()

    @pytest.mark.parametrize(
        "path",
        [
            "/api/meta",
            "/api/overview",
            "/api/counties",
            "/api/counties/Cook",
            "/api/providers",
            "/api/providers/500001",
            "/api/recruitment",
        ],
    )
    def test_database_errors_never_expose_the_configured_path(
        self, client: TestClient, tmp_path, path
    ):
        from app.db import PUBLIC_UNAVAILABLE_MESSAGE
        from app.settings import get_settings

        settings = get_settings()
        original = settings.database_path
        missing = tmp_path / "sentinel-private-path" / "capacity.db"
        settings.database_path = missing
        try:
            response = client.get(path)
        finally:
            settings.database_path = original

        assert response.status_code == 503
        assert response.json() == {"detail": PUBLIC_UNAVAILABLE_MESSAGE}
        assert str(missing) not in response.text

    def test_openapi_schema_is_served(self, client: TestClient):
        schema = client.get("/openapi.json").json()
        assert schema["info"]["title"] == "Capacity Compass API"
        assert "/api/providers" in schema["paths"]


class TestSinglePageAppMount:
    """The frontend is served by this process in production.

    These tests skip when no build is present, which is the normal state
    during backend development.
    """

    @pytest.fixture(autouse=True)
    def require_build(self):
        from app.main import FRONTEND_DIST

        if not (FRONTEND_DIST / "index.html").exists():
            pytest.skip("no frontend build present")

    def test_the_api_is_not_shadowed_by_the_catch_all(self, client: TestClient):
        assert client.get("/api/meta").headers["content-type"].startswith("application/json")
        assert client.get("/health").json()["status"] == "ok"

    def test_a_client_side_route_falls_back_to_the_shell(self, client: TestClient):
        response = client.get("/renewals")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]

    def test_static_assets_support_a_bounded_range_request(self, client: TestClient):
        from app.main import FRONTEND_DIST

        asset = next((FRONTEND_DIST / "assets").glob("*.js"))
        response = client.get(
            f"/assets/{asset.name}",
            headers={"Range": "bytes=0-15"},
        )
        assert response.status_code == 206
        assert response.headers["content-range"].startswith("bytes 0-15/")
        assert len(response.content) == 16

    @pytest.mark.parametrize(
        ("range_header", "expected_status"),
        [
            ("bytes=not-a-range", 400),
            ("bytes=999999999-", 416),
        ],
    )
    def test_static_assets_reject_invalid_ranges(
        self,
        client: TestClient,
        range_header,
        expected_status,
    ):
        from app.main import FRONTEND_DIST

        asset = next((FRONTEND_DIST / "assets").glob("*.js"))
        response = client.get(
            f"/assets/{asset.name}",
            headers={"Range": range_header},
        )
        assert response.status_code == expected_status

    @pytest.mark.parametrize(
        "path",
        ["../backend/capacity.db", "../../etc/passwd", "..%2f..%2fetc%2fpasswd"],
    )
    def test_traversal_attempts_cannot_escape_the_build_directory(self, client: TestClient, path):
        """A crafted path must return the shell, never a file from outside dist."""
        response = client.get(f"/{path}")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert b"root:" not in response.content
        assert b"SQLite format" not in response.content
