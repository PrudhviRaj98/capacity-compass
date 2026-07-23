/**
 * API contract.
 *
 * Mirrors `backend/app/schemas.py`. Keeping the two in step is enforced by
 * `backend/tests/test_contract.py`, which parses this file and diffs the field
 * names against the Pydantic models — so a rename on either side fails CI
 * rather than surfacing as an undefined value in the browser.
 */

export type TriageTier = 'Act now' | 'Reach out' | 'Confirm renewal' | 'Routine'

export const TRIAGE_TIERS: readonly TriageTier[] = [
  'Act now',
  'Reach out',
  'Confirm renewal',
  'Routine',
]

export interface Meta {
  as_of_date: string
  window_start: string
  engagement_window_days: number
  imminent_expiry_days: number
  source_providers: number
  source_children: number
  source_placements: number
  foster_home_placements: number
  counties: number
}

export interface TrendPoint {
  month: string
  active_homes: number
  new_licenses: number
  exits: number
}

export interface WindDownRow {
  cohort: string
  homes: number
  baseline_occupancy: number
  final_occupancy: number
  change: number
  share_fully_idle: number
}

export interface ExpiryBucket {
  label: string
  days_from: number
  days_to: number | null
  homes: number
}

export interface Overview {
  as_of_date: string
  open_homes: number
  peak_homes: number
  peak_month: string | null
  change_from_peak_pct: number | null
  new_licenses_12m: number
  exits_12m: number
  net_change_12m: number
  children_in_care: number
  children_per_open_home: number | null
  in_county_rate: number | null
  median_utilization: number | null
  homes_occupied_now: number
  act_now_homes: number
  teen_homes: number
  teens_in_care: number
  trend: TrendPoint[]
  expiry_schedule: ExpiryBucket[]
  triage_counts: Partial<Record<TriageTier, number>>
  winddown: WindDownRow[]
}

export interface CountySummary {
  name: string
  open_homes: number
  closed_homes: number
  peak_homes: number
  change_from_peak_pct: number | null
  new_licenses_12m: number
  exits_12m: number
  net_change_12m: number
  children_in_care: number
  children_per_open_home: number | null
  in_county_rate: number | null
  median_utilization: number | null
  act_now_homes: number
  expiring_90d: number
  teen_homes: number
  teens_in_care: number
}

export interface AgeGapRow {
  age: number
  children_in_care: number
  homes_accepting: number
  children_per_home: number | null
}

export interface FlowRow {
  county: string
  placements: number
  children: number
  share: number
}

export interface CountyDetail {
  summary: CountySummary
  trend: TrendPoint[]
  age_gap: AgeGapRow[]
  sends_children_to: FlowRow[]
  receives_children_from: FlowRow[]
  triage_counts: Partial<Record<TriageTier, number>>
}

export interface ProviderRow {
  id_provider: number
  county: string
  license_start: string
  license_end: string
  days_to_expiry: number | null
  min_age: number
  max_age: number
  utilization: number | null
  engagement_recent: number
  engagement_change: number
  occupied_now: boolean
  days_idle: number | null
  engagement_label: string
  children_now: number
  placements_total: number
  children_total: number
  triage_tier: TriageTier | null
  triage_reasons: string[]
}

export interface ProviderPage {
  items: ProviderRow[]
  total: number
  limit: number
  offset: number
}

export interface RecruitmentTarget {
  county: string
  age_from: number
  age_to: number
  children_in_care: number
  homes_accepting: number
  children_per_home: number | null
  homes_needed: number
  in_county_rate: number | null
  net_change_12m: number
}

export interface RecruitmentSummary {
  statewide_age_gap: AgeGapRow[]
  targets: RecruitmentTarget[]
  benchmark_children_per_home: Record<string, number>
}
