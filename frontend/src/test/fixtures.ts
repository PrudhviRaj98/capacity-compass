/**
 * Response fixtures.
 *
 * Shapes and magnitudes mirror the real API so a page cannot pass here and
 * then divide by zero in production. `stubApi` routes by path, and any request
 * a test did not anticipate fails loudly rather than resolving to undefined.
 */

import { vi } from 'vitest'
import type {
  CountyDetail,
  CountySummary,
  Meta,
  Overview,
  ProviderPage,
  ProviderRow,
  RecruitmentSummary,
  TrendPoint,
} from '../api/types'

export const meta: Meta = {
  as_of_date: '2026-07-01',
  window_start: '2022-01-01',
  engagement_window_days: 180,
  imminent_expiry_days: 90,
  source_providers: 6063,
  source_children: 16139,
  source_placements: 51994,
  foster_home_placements: 32859,
  counties: 103,
}

const trend: TrendPoint[] = [
  { month: '2024-03', active_homes: 4889, new_licenses: 33, exits: 30 },
  { month: '2025-06', active_homes: 4517, new_licenses: 23, exits: 82 },
  { month: '2026-06', active_homes: 3395, new_licenses: 0, exits: 172 },
]

export const overview: Overview = {
  as_of_date: '2026-07-01',
  open_homes: 3395,
  peak_homes: 4889,
  peak_month: '2024-03',
  change_from_peak_pct: -30.6,
  new_licenses_12m: 159,
  exits_12m: 1281,
  net_change_12m: -1122,
  children_in_care: 8071,
  children_per_open_home: 2.377,
  in_county_rate: 0.3464,
  median_utilization: 0.6967,
  homes_occupied_now: 2733,
  act_now_homes: 362,
  teen_homes: 1152,
  teens_in_care: 2855,
  trend,
  expiry_schedule: [
    { label: 'Within 30 days', days_from: 0, days_to: 30, homes: 519 },
    { label: '31-60 days', days_from: 31, days_to: 60, homes: 482 },
    { label: '61-90 days', days_from: 61, days_to: 90, homes: 456 },
    { label: '91-180 days', days_from: 91, days_to: 180, homes: 1263 },
    { label: 'Over 180 days', days_from: 181, days_to: null, homes: 675 },
  ],
  triage_counts: { 'Act now': 362, 'Reach out': 307, 'Confirm renewal': 1095, Routine: 1631 },
  winddown: [
    {
      cohort: 'License ended',
      homes: 1606,
      baseline_occupancy: 0.508,
      final_occupancy: 0.264,
      change: -0.244,
      share_fully_idle: 0.185,
    },
    {
      cohort: 'License still open',
      homes: 3117,
      baseline_occupancy: 0.668,
      final_occupancy: 0.786,
      change: 0.118,
      share_fully_idle: 0.004,
    },
  ],
}

export const cookSummary: CountySummary = {
  name: 'Cook',
  open_homes: 156,
  closed_homes: 162,
  peak_homes: 243,
  change_from_peak_pct: -35.8,
  new_licenses_12m: 13,
  exits_12m: 71,
  net_change_12m: -58,
  children_in_care: 1933,
  children_per_open_home: 12.39,
  in_county_rate: 0.1622,
  median_utilization: 0.6395,
  act_now_homes: 21,
  expiring_90d: 73,
  teen_homes: 55,
  teens_in_care: 690,
}

export const counties: CountySummary[] = [
  cookSummary,
  { ...cookSummary, name: 'DuPage', open_homes: 276, children_in_care: 951, children_per_open_home: 3.45, in_county_rate: 0.32, act_now_homes: 22, net_change_12m: -70 },
  { ...cookSummary, name: 'Lake', open_homes: 342, children_in_care: 818, children_per_open_home: 2.39, in_county_rate: 0.538, act_now_homes: 47, net_change_12m: -102 },
]

const ageGap = Array.from({ length: 18 }, (_, age) => ({
  age,
  children_in_care: 100 + age * 25,
  homes_accepting: 2400 - age * 80,
  children_per_home: (100 + age * 25) / (2400 - age * 80),
}))

export const cookDetail: CountyDetail = {
  summary: cookSummary,
  trend,
  age_gap: ageGap,
  sends_children_to: [
    { county: 'Kane', placements: 1357, children: 1113, share: 0.171 },
    { county: 'Cook', placements: 1285, children: 1075, share: 0.162 },
  ],
  receives_children_from: [{ county: 'Cook', placements: 1285, children: 1075, share: 0.898 }],
  triage_counts: { 'Act now': 21, 'Reach out': 15, 'Confirm renewal': 52, Routine: 68 },
}

export const actNowHome: ProviderRow = {
  id_provider: 500662,
  county: 'Cook',
  license_start: '2023-02-28',
  license_end: '2026-07-02',
  days_to_expiry: 1,
  min_age: 12,
  max_age: 18,
  utilization: 0.7071,
  engagement_recent: 0.06,
  engagement_change: -0.94,
  occupied_now: false,
  days_idle: 170,
  engagement_label: 'Vacant 3-6 months',
  children_now: 0,
  placements_total: 1,
  children_total: 1,
  triage_tier: 'Act now',
  triage_reasons: [
    'License expires tomorrow',
    'Empty for about 6 months',
    'Occupancy down 94 points against the previous six months',
  ],
}

export const providerPage: ProviderPage = {
  items: [
    actNowHome,
    // Kept internally consistent with its reasons: an inconsistent fixture
    // can hide a real formatting bug behind a plausible-looking render.
    {
      ...actNowHome,
      id_provider: 502128,
      county: 'Fulton',
      license_start: '2021-05-23',
      license_end: '2026-08-14',
      days_to_expiry: 44,
      min_age: 13,
      max_age: 18,
      triage_tier: 'Confirm renewal',
      occupied_now: true,
      children_now: 2,
      engagement_recent: 1,
      engagement_change: 0,
      days_idle: 0,
      engagement_label: 'Currently placed',
      utilization: 0.9653,
      placements_total: 11,
      children_total: 11,
      triage_reasons: ['License expires in 44 days', 'Currently caring for 2 children'],
    },
  ],
  total: 362,
  limit: 25,
  offset: 0,
}

export const recruitment: RecruitmentSummary = {
  statewide_age_gap: ageGap,
  targets: [
    { county: 'Cook', age_from: 0, age_to: 5, children_in_care: 431, homes_accepting: 99, children_per_home: 4.36, homes_needed: 405, in_county_rate: 0.1622, net_change_12m: -58 },
    { county: 'Cook', age_from: 13, age_to: 17, children_in_care: 690, homes_accepting: 54, children_per_home: 12.87, homes_needed: 227, in_county_rate: 0.1622, net_change_12m: -58 },
  ],
  benchmark_children_per_home: { 'Ages 0-5': 0.86, 'Ages 6-12': 1.63, 'Ages 13-17': 2.46 },
}

type Route = [matcher: RegExp, body: unknown]

const DEFAULT_ROUTES: Route[] = [
  [/^\/api\/meta/, meta],
  [/^\/api\/overview/, overview],
  [/^\/api\/counties\/[^?]+/, cookDetail],
  [/^\/api\/counties/, counties],
  [/^\/api\/providers\/\d+/, actNowHome],
  [/^\/api\/providers/, providerPage],
  [/^\/api\/recruitment/, recruitment],
]

/** Install a fetch stub. Extra routes take precedence over the defaults. */
export function stubApi(overrides: Route[] = []) {
  const routes = [...overrides, ...DEFAULT_ROUTES]

  return vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const url = typeof input === 'string' ? input : (input as Request).url
    const path = url.replace(/^https?:\/\/[^/]+/, '')
    const match = routes.find(([matcher]) => matcher.test(path))

    if (!match) throw new Error(`No fixture registered for ${path}`)
    return new Response(JSON.stringify(match[1]), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })
  })
}

/** Install a stub that fails, for testing error states. */
export function stubApiFailure(status = 500) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation(
    async () =>
      new Response(JSON.stringify({ detail: 'Upstream exploded' }), {
        status,
        headers: { 'Content-Type': 'application/json' },
      }),
  )
}
