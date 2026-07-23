/**
 * Statewide position.
 *
 * Ordered as an argument rather than a grid of charts: how much capacity there
 * is, which way it is moving, what is due for renewal next, and where to start.
 */

import { Link } from 'react-router-dom'
import { useApi } from '../api/client'
import type { Overview as OverviewData, TriageTier } from '../api/types'
import { TRIAGE_TIERS } from '../api/types'
import { FlowChart, SupplyTrendChart } from '../components/Charts'
import {
  Bar,
  Card,
  ErrorState,
  Loading,
  Note,
  PageHeader,
  Stat,
  TIER_DESCRIPTIONS,
  TierBadge,
} from '../components/Primitives'
import { count, decimal, monthLabel, oneIn, percent, percentPoints, signed } from '../lib/format'

export function Overview() {
  const { data, error, loading, reload } = useApi<OverviewData>('/api/overview')

  if (loading) return <Loading label="Loading the statewide picture" />
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (!data) return null

  const lostSincePeak = data.peak_homes - data.open_homes
  const trailing = data.trend.slice(-12)

  return (
    <>
      <PageHeader
        title="Statewide capacity"
        lede="Licensed foster homes are the constraint on where children can be placed. This page shows how many there are, which way the number is moving, and what needs attention first."
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="Licensed foster homes"
          value={count(data.open_homes)}
          caption={
            data.peak_month
              ? `${percentPoints(data.change_from_peak_pct)} against the peak of ${count(data.peak_homes)} in ${monthLabel(data.peak_month)} — ${count(lostSincePeak)} fewer homes`
              : undefined
          }
          sentiment={(data.change_from_peak_pct ?? 0) < -10 ? 'bad' : 'neutral'}
          emphasis
        />
        <Stat
          label="Children in care"
          value={count(data.children_in_care)}
          caption={`${decimal(data.children_per_open_home, 1)} children for every licensed home`}
          emphasis
        />
        <Stat
          label="Net change, last 12 months"
          value={signed(data.net_change_12m)}
          caption={`${count(data.new_licenses_12m)} newly licensed against ${count(data.exits_12m)} licenses ended`}
          sentiment={data.net_change_12m < 0 ? 'bad' : 'good'}
          emphasis
        />
        <Stat
          label="Placed in their home county"
          value={percent(data.in_county_rate)}
          caption={`Only ${oneIn(data.in_county_rate)} foster home placements keeps a child in the county they were removed from`}
          sentiment="warn"
          emphasis
        />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        <Card
          className="lg:col-span-3"
          title="Licensed homes over time"
          subtitle="Homes holding a valid license on the last day of each month. The marker is the peak."
        >
          <SupplyTrendChart data={data.trend} peakMonth={data.peak_month} />
          <Note>
            Capacity grew through 2022 and 2023, turned over in early 2024, and has fallen every
            month since. The decline is not a recruitment problem alone — it is recruitment failing
            to keep pace with exits.
          </Note>
        </Card>

        <Card
          className="lg:col-span-2"
          title="Homes gained and lost"
          subtitle="Newly licensed homes against licenses ending, by month."
        >
          <FlowChart data={trailing} />
          <Note>
            Over the last twelve months {count(data.new_licenses_12m)} homes were licensed and{' '}
            {count(data.exits_12m)} licenses ended — roughly{' '}
            {decimal(data.exits_12m / Math.max(data.new_licenses_12m, 1), 0)} homes lost for every
            one recruited.
          </Note>
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <RenewalCalendar data={data} />
        <WhereToStart data={data} />
      </div>

      <WindDownPanel data={data} />
    </>
  )
}

function RenewalCalendar({ data }: { data: OverviewData }) {
  const total = data.expiry_schedule.reduce((sum, bucket) => sum + bucket.homes, 0)

  return (
    <Card
      title="Renewal calendar"
      subtitle="When each currently licensed home's license comes up. Every open license in this extract falls due within eight months."
    >
      <table className="w-full">
        <caption className="sr-only">Licensed homes by time until license expiry</caption>
        <thead>
          <tr className="border-b border-ink-100">
            <th scope="col" className="th">Expires</th>
            <th scope="col" className="th text-right">Homes</th>
            <th scope="col" className="th w-1/3">Share</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-ink-50">
          {data.expiry_schedule.map((bucket) => (
            <tr key={bucket.label}>
              <th scope="row" className="td font-medium">{bucket.label}</th>
              <td className="td text-right font-semibold">{count(bucket.homes)}</td>
              <td className="td">
                <div className="flex items-center gap-2">
                  <Bar share={total ? bucket.homes / total : 0} tone={bucket.days_from <= 60 ? 'warn' : 'ink'} />
                  <span className="w-10 shrink-0 text-right text-xs text-ink-500">
                    {percent(total ? bucket.homes / total : 0)}
                  </span>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Note>
        {count(data.homes_occupied_now)} of {count(data.open_homes)} licensed homes have a child
        placed today. The rest are licensed capacity that is not currently being used.
      </Note>
    </Card>
  )
}

function WhereToStart({ data }: { data: OverviewData }) {
  return (
    <Card
      title="Where to start"
      subtitle="Every open license sorted into one of four queues, based on when it expires and whether the home is still fostering."
    >
      <ul className="space-y-2.5">
        {TRIAGE_TIERS.map((tier: TriageTier) => {
          const homes = data.triage_counts[tier] ?? 0
          return (
            <li key={tier}>
              <Link
                to={`/renewals?tier=${encodeURIComponent(tier)}`}
                className="flex items-center gap-4 rounded-lg border border-ink-200 px-4 py-3 transition-colors hover:border-ink-400 hover:bg-ink-50"
              >
                <span className="w-32 shrink-0">
                  <TierBadge tier={tier} />
                </span>
                <span className="min-w-0 flex-1 text-sm text-ink-600">{TIER_DESCRIPTIONS[tier]}</span>
                <span className="shrink-0 text-lg font-semibold tabular-nums text-ink-900">
                  {count(homes)}
                </span>
              </Link>
            </li>
          )
        })}
      </ul>
      <Note>
        The {count(data.triage_counts['Act now'] ?? 0)} homes in <strong>Act now</strong> are the ones
        most likely to be lost by default: their license lapses within 90 days and they have
        already stopped taking placements.
      </Note>
    </Card>
  )
}

function WindDownPanel({ data }: { data: OverviewData }) {
  if (data.winddown.length === 0) return null

  const ended = data.winddown.find((row) => row.cohort === 'License ended')
  const open = data.winddown.find((row) => row.cohort === 'License still open')

  return (
    <Card
      className="mt-6"
      title="Why engagement is the signal to watch"
      subtitle="Homes that left the system stopped fostering well before their license ended. Homes that stayed did the opposite."
    >
      <div className="overflow-x-auto">
        <table className="w-full min-w-[36rem]">
          <caption className="sr-only">
            Occupancy in a home's final six months compared with its own earlier baseline
          </caption>
          <thead>
            <tr className="border-b border-ink-100">
              <th scope="col" className="th">Homes</th>
              <th scope="col" className="th text-right">Count</th>
              <th scope="col" className="th text-right">Occupied, 12–6 months before</th>
              <th scope="col" className="th text-right">Occupied, final 6 months</th>
              <th scope="col" className="th text-right">Change</th>
              <th scope="col" className="th text-right">Went fully empty</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-ink-50">
            {data.winddown.map((row) => {
              const declining = row.change < 0
              return (
                <tr key={row.cohort}>
                  <th scope="row" className="td font-medium">{row.cohort}</th>
                  <td className="td text-right">{count(row.homes)}</td>
                  <td className="td text-right">{percent(row.baseline_occupancy)}</td>
                  <td className="td text-right">{percent(row.final_occupancy)}</td>
                  <td
                    className={`td text-right font-semibold ${declining ? 'text-signal-act' : 'text-signal-routine'}`}
                  >
                    {declining ? '−' : '+'}
                    {Math.abs(row.change * 100).toFixed(1)} pts
                  </td>
                  <td className="td text-right">{percent(row.share_fully_idle, 1)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {ended && open && (
        <Note>
          Homes whose license ended were occupied {percent(ended.baseline_occupancy)} of the time a
          year out, and only {percent(ended.final_occupancy)} in their final six months. Homes that
          stayed licensed went the other way, from {percent(open.baseline_occupancy)} to{' '}
          {percent(open.final_occupancy)}. {percent(ended.share_fully_idle, 1)} of exiting homes took
          no placement at all in their last six months, against{' '}
          {percent(open.share_fully_idle, 1)} of the homes that stayed. That gap is why the renewal
          queues below key off current engagement rather than license dates alone.
        </Note>
      )}
    </Card>
  )
}
