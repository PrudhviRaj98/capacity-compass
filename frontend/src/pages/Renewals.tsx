/**
 * The renewal worklist.
 *
 * This is the page a licensing worker keeps open. Filters live in the URL so a
 * particular view — say, Cook County homes expiring inside 30 days — can be
 * bookmarked or pasted into an email, and every row carries the reasons it was
 * flagged so nobody has to take the ranking on trust.
 */

import { useMemo } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useApi, toQuery } from '../api/client'
import type { CountySummary, ProviderPage, ProviderRow, TriageTier } from '../api/types'
import { TRIAGE_TIERS } from '../api/types'
import {
  Card,
  Empty,
  ErrorState,
  Loading,
  Note,
  PageHeader,
  TIER_DESCRIPTIONS,
  TierBadge,
} from '../components/Primitives'
import { count, downloadCsv, expiryPhrase, percent, plural, shortDate, toCsv } from '../lib/format'

const PAGE_SIZE = 25
const MAX_SAFE_PAGE = Math.floor(Number.MAX_SAFE_INTEGER / PAGE_SIZE)

const EXPIRY_CHOICES = [
  { value: '', label: 'Any expiry date' },
  { value: '30', label: 'Expiring within 30 days' },
  { value: '60', label: 'Expiring within 60 days' },
  { value: '90', label: 'Expiring within 90 days' },
  { value: '180', label: 'Expiring within 6 months' },
]

const SORT_CHOICES = [
  { value: 'days_to_expiry', label: 'Soonest to expire' },
  { value: 'engagement_recent', label: 'Least active' },
  { value: 'engagement_change', label: 'Steepest drop in activity' },
  { value: 'children_now', label: 'Most children placed' },
  { value: 'county', label: 'County' },
]

function allowedValue(value: string | null, choices: readonly string[], fallback = ''): string {
  return value !== null && choices.includes(value) ? value : fallback
}

function pageFrom(value: string | null): number {
  if (value === null || !/^\d+$/.test(value)) return 0
  const parsed = Number(value)
  return Number.isSafeInteger(parsed) && parsed >= 1 && parsed <= MAX_SAFE_PAGE + 1
    ? parsed - 1
    : 0
}

export function Renewals() {
  const [params, setParams] = useSearchParams()

  const tier = allowedValue(params.get('tier'), TRIAGE_TIERS)
  const county = params.get('county') ?? ''
  const expiringWithin = allowedValue(
    params.get('expiring_within'),
    EXPIRY_CHOICES.map(({ value }) => value),
  )
  const decliningOnly = params.get('declining_only') === 'true'
  const sort = allowedValue(
    params.get('sort'),
    SORT_CHOICES.map(({ value }) => value),
    'days_to_expiry',
  )
  const page = pageFrom(params.get('page'))

  const query = useMemo(
    () =>
      toQuery({
        tier: tier || null,
        county: county || null,
        expiring_within: expiringWithin || null,
        declining_only: decliningOnly,
        sort,
        order: sort === 'children_now' ? 'desc' : 'asc',
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      }),
    [tier, county, expiringWithin, decliningOnly, sort, page],
  )

  const { data, error, loading, reload } = useApi<ProviderPage>(`/api/providers${query}`)
  const { data: counties } = useApi<CountySummary[]>('/api/counties?sort=name&order=asc')

  /** Filter changes always reset paging — otherwise you land on an empty page 4. */
  const update = (key: string, value: string | null) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    next.delete('page')
    setParams(next, { replace: true })
  }

  const moveToPage = (nextPage: number) => {
    const next = new URLSearchParams(params)
    if (nextPage > 0) next.set('page', String(nextPage + 1))
    else next.delete('page')
    setParams(next, { replace: true })
  }

  const exportCsv = () => {
    if (!data) return
    downloadCsv(
      `renewal-worklist-${new Date().toISOString().slice(0, 10)}.csv`,
      toCsv(
        ['Provider ID', 'County', 'Queue', 'License expires', 'Days to expiry',
         'Children placed now', 'Occupied last 6 months', 'Change vs previous 6 months',
         'Accepts ages', 'Why flagged'],
        data.items.map((home) => [
          home.id_provider,
          home.county,
          home.triage_tier ?? 'License ended',
          home.license_end,
          home.days_to_expiry,
          home.children_now,
          percent(home.engagement_recent),
          `${home.engagement_change >= 0 ? '+' : ''}${(home.engagement_change * 100).toFixed(0)} pts`,
          `${home.min_age}-${home.max_age}`,
          home.triage_reasons.join('; '),
        ]),
      ),
    )
  }

  const lastPage = data ? Math.max(0, Math.ceil(data.total / PAGE_SIZE) - 1) : 0

  return (
    <>
      <PageHeader
        title="Renewal worklist"
        lede="Every currently licensed foster home, sorted so the ones at risk of being lost by default come first. Each row shows why it was flagged."
        actions={
          <button type="button" className="btn" onClick={exportCsv} disabled={!data?.items.length}>
            Export this view (CSV)
          </button>
        }
      />

      <Card className="mb-6">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="block">
            <span className="mb-1 block text-sm font-medium text-ink-700">Queue</span>
            <select className="field" value={tier} onChange={(e) => update('tier', e.target.value)}>
              <option value="">All queues</option>
              {TRIAGE_TIERS.map((option: TriageTier) => (
                <option key={option} value={option}>{option}</option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="mb-1 block text-sm font-medium text-ink-700">County</span>
            <select className="field" value={county} onChange={(e) => update('county', e.target.value)}>
              <option value="">All counties</option>
              {counties?.map((option) => (
                <option key={option.name} value={option.name}>{option.name}</option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="mb-1 block text-sm font-medium text-ink-700">License expiry</span>
            <select
              className="field"
              value={expiringWithin}
              onChange={(e) => update('expiring_within', e.target.value)}
            >
              {EXPIRY_CHOICES.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="mb-1 block text-sm font-medium text-ink-700">Order by</span>
            <select className="field" value={sort} onChange={(e) => update('sort', e.target.value)}>
              {SORT_CHOICES.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
          </label>
        </div>

        <label className="mt-3 inline-flex items-center gap-2 text-sm text-ink-700">
          <input
            type="checkbox"
            className="h-4 w-4 rounded border-ink-300 text-ink-700 focus:ring-ink-600"
            checked={decliningOnly}
            onChange={(e) => update('declining_only', e.target.checked ? 'true' : null)}
          />
          Only homes taking fewer placements than six months ago
        </label>

        {tier && <Note>{TIER_DESCRIPTIONS[tier as TriageTier]}</Note>}
      </Card>

      {loading && <Loading label="Loading homes" />}
      {error && <ErrorState message={error} onRetry={reload} />}

      {data && !loading && (
        <>
          <p className="mb-3 text-sm text-ink-600" aria-live="polite">
            {data.total === 0
              ? 'No homes match these filters.'
              : `${count(data.total)} home${data.total === 1 ? '' : 's'} — showing ${count(page * PAGE_SIZE + 1)} to ${count(Math.min((page + 1) * PAGE_SIZE, data.total))}.`}
          </p>

          {data.items.length === 0 ? (
            <Card><Empty title="Nothing here" hint="Try widening the filters above." /></Card>
          ) : (
            <ul className="space-y-3">
              {data.items.map((home) => <HomeCard key={home.id_provider} home={home} />)}
            </ul>
          )}

          {lastPage > 0 && (
            <nav className="mt-6 flex items-center justify-between" aria-label="Pagination">
              <button
                type="button"
                className="btn"
                disabled={page === 0}
                onClick={() => moveToPage(page - 1)}
              >
                ← Previous
              </button>
              <span className="text-sm text-ink-500">Page {page + 1} of {lastPage + 1}</span>
              <button
                type="button"
                className="btn"
                disabled={page >= lastPage}
                onClick={() => moveToPage(page + 1)}
              >
                Next →
              </button>
            </nav>
          )}
        </>
      )}
    </>
  )
}

function HomeCard({ home }: { home: ProviderRow }) {
  const urgent = home.triage_tier === 'Act now'

  return (
    <li
      className={`card px-5 py-4 ${urgent ? 'border-l-4 border-l-signal-act' : ''}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="font-semibold text-ink-900">
              Home <span className="font-mono text-ink-700">#{home.id_provider}</span>
            </h2>
            <TierBadge tier={home.triage_tier} />
            <span className="text-sm text-ink-500">{home.county} County</span>
          </div>

          <ul className="mt-2.5 space-y-1">
            {home.triage_reasons.map((reason) => (
              <li key={reason} className="flex gap-2 text-sm text-ink-600">
                <span aria-hidden="true" className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-ink-400" />
                {reason}
              </li>
            ))}
          </ul>
        </div>

        <dl className="grid shrink-0 grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-4">
          <Field label="License expires" value={expiryPhrase(home.days_to_expiry)} sub={shortDate(home.license_end)} />
          <Field label="Children now" value={count(home.children_now)} sub={`${count(home.children_total)} all time`} />
          <Field
            label="Occupied"
            value={percent(home.engagement_recent)}
            sub="last 6 months"
            tone={home.engagement_recent < 0.25 ? 'bad' : undefined}
          />
          <Field
            label="Change"
            value={`${home.engagement_change >= 0 ? '+' : '−'}${Math.abs(home.engagement_change * 100).toFixed(0)} pts`}
            sub="vs previous 6 months"
            tone={home.engagement_change <= -0.2 ? 'bad' : undefined}
          />
        </dl>
      </div>

      <p className="mt-3 border-t border-ink-100 pt-2.5 text-xs text-ink-500">
        Licensed {shortDate(home.license_start)} · accepts ages {home.min_age}–{home.max_age} ·{' '}
        {count(home.placements_total)} {plural(home.placements_total, 'placement')} to{' '}
        {count(home.children_total)} {plural(home.children_total, 'child', 'children')}
      </p>
    </li>
  )
}

function Field({
  label,
  value,
  sub,
  tone,
}: {
  label: string
  value: string
  sub?: string
  tone?: 'bad'
}) {
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-ink-400">{label}</dt>
      <dd className={`mt-0.5 font-semibold tabular-nums ${tone === 'bad' ? 'text-signal-act' : 'text-ink-900'}`}>
        {value}
      </dd>
      {sub && <dd className="text-xs text-ink-400">{sub}</dd>}
    </div>
  )
}
