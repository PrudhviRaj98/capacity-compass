"""API response models.

These are the contract. Typing every response means the OpenAPI schema stays
accurate for free, and the frontend's TypeScript types are generated from the
same source of truth rather than hand-maintained alongside it.
"""

from __future__ import annotations

from datetime import date
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class TriageTier(str, Enum):
    ACT_NOW = "Act now"
    REACH_OUT = "Reach out"
    CONFIRM = "Confirm renewal"
    ROUTINE = "Routine"


class Model(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# --- Meta ---------------------------------------------------------------
class Meta(Model):
    as_of_date: date = Field(description="Last day covered by the extract; every figure is as of this date.")
    window_start: date
    engagement_window_days: int
    imminent_expiry_days: int
    source_providers: int
    source_children: int
    source_placements: int
    foster_home_placements: int
    counties: int


# --- Overview -----------------------------------------------------------
class TrendPoint(Model):
    month: str = Field(description="YYYY-MM")
    active_homes: int
    new_licenses: int
    exits: int


class WindDownRow(Model):
    cohort: str
    homes: int
    baseline_occupancy: float
    final_occupancy: float
    change: float
    share_fully_idle: float


class ExpiryBucket(Model):
    label: str
    days_from: int
    days_to: int | None
    homes: int


class Overview(Model):
    as_of_date: date
    open_homes: int
    peak_homes: int
    peak_month: str | None
    change_from_peak_pct: float | None
    new_licenses_12m: int
    exits_12m: int
    net_change_12m: int
    children_in_care: int
    children_per_open_home: float | None
    in_county_rate: float | None
    median_utilization: float | None
    homes_occupied_now: int
    act_now_homes: int
    teen_homes: int
    teens_in_care: int
    trend: list[TrendPoint]
    expiry_schedule: list[ExpiryBucket]
    triage_counts: dict[str, int]
    winddown: list[WindDownRow]


# --- Counties -----------------------------------------------------------
class CountySummary(Model):
    name: str
    open_homes: int
    closed_homes: int
    peak_homes: int
    change_from_peak_pct: float | None
    new_licenses_12m: int
    exits_12m: int
    net_change_12m: int
    children_in_care: int
    children_per_open_home: float | None
    in_county_rate: float | None
    median_utilization: float | None
    act_now_homes: int
    expiring_90d: int
    teen_homes: int
    teens_in_care: int


class AgeGapRow(Model):
    age: int
    children_in_care: int
    homes_accepting: int
    children_per_home: float | None


class FlowRow(Model):
    county: str
    placements: int
    children: int
    share: float


class CountyDetail(Model):
    summary: CountySummary
    trend: list[TrendPoint]
    age_gap: list[AgeGapRow]
    sends_children_to: list[FlowRow] = Field(
        description="Where this county's children are placed, busiest first."
    )
    receives_children_from: list[FlowRow] = Field(
        description="Which counties send children into this county's homes."
    )
    triage_counts: dict[str, int]


# --- Providers ----------------------------------------------------------
class ProviderRow(Model):
    id_provider: int
    county: str
    license_start: date
    license_end: date
    days_to_expiry: int | None
    min_age: int
    max_age: int
    utilization: float | None
    engagement_recent: float
    engagement_change: float
    occupied_now: bool
    days_idle: int | None
    engagement_label: str
    children_now: int
    placements_total: int
    children_total: int
    triage_tier: TriageTier | None
    triage_reasons: list[str]


class ProviderPage(Model):
    items: list[ProviderRow]
    total: int
    limit: int
    offset: int


# --- Recruitment --------------------------------------------------------
class RecruitmentTarget(Model):
    county: str
    age_from: int
    age_to: int
    children_in_care: int
    homes_accepting: int
    children_per_home: float | None
    homes_needed: int = Field(
        description="Additional homes accepting this age band that would bring the county "
                    "to the statewide median load for the same band."
    )
    in_county_rate: float | None
    net_change_12m: int


class RecruitmentSummary(Model):
    statewide_age_gap: list[AgeGapRow]
    targets: list[RecruitmentTarget]
    benchmark_children_per_home: dict[str, float]
