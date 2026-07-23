/**
 * One county in full.
 *
 * The flow tables are the point of this page. A county lead knows their own
 * headcount; what they usually cannot see is that most of their children are
 * being placed in someone else's county, and which counties are absorbing them.
 */

import { Link, useParams } from 'react-router-dom'
import { useApi } from '../api/client'
import type { CountyDetail as CountyDetailData, FlowRow, TriageTier } from '../api/types'
import { TRIAGE_TIERS } from '../api/types'
import { AgeGapChart, SupplyTrendChart } from '../components/Charts'
import {
  Bar,
  Card,
  Empty,
  ErrorState,
  Loading,
  Note,
  PageHeader,
  Stat,
  TierBadge,
} from '../components/Primitives'
import { count, decimal, percent, percentPoints, signed } from '../lib/format'

export function CountyDetail() {
  const { name = '' } = useParams<{ name: string }>()
  const { data, error, loading, reload } = useApi<CountyDetailData>(
    `/api/counties/${encodeURIComponent(name)}`,
    Boolean(name),
  )

  if (loading) return <Loading label={`Loading ${name} County`} />
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (!data) return null

  const { summary } = data
  const keptInCounty = summary.in_county_rate ?? 0

  return (
    <>
      <nav aria-label="Breadcrumb" className="mb-4 text-sm">
        <Link to="/counties" className="link">All counties</Link>
        <span className="mx-2 text-ink-400" aria-hidden="true">/</span>
        <span className="text-ink-600">{summary.name}</span>
      </nav>

      <PageHeader
        title={`${summary.name} County`}
        lede={`${count(summary.children_in_care)} children from this county are in care, and ${count(summary.open_homes)} licensed foster homes sit within it.`}
        actions={
          <Link to={`/renewals?county=${encodeURIComponent(summary.name)}`} className="btn">
            Open the renewal worklist
          </Link>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="Licensed homes"
          value={count(summary.open_homes)}
          caption={
            summary.peak_homes
              ? `${percentPoints(summary.change_from_peak_pct)} against a peak of ${count(summary.peak_homes)}`
              : undefined
          }
          sentiment={(summary.change_from_peak_pct ?? 0) <= -25 ? 'bad' : 'neutral'}
        />
        <Stat
          label="Children per home"
          value={decimal(summary.children_per_open_home, 1)}
          caption={`${count(summary.children_in_care)} children in care`}
          sentiment={(summary.children_per_open_home ?? 0) >= 5 ? 'bad' : 'neutral'}
        />
        <Stat
          label="Placed in county"
          value={percent(summary.in_county_rate)}
          caption={`${percent(1 - keptInCounty)} of placements move a child out of their home county`}
          sentiment={keptInCounty < 0.25 ? 'bad' : keptInCounty < 0.5 ? 'warn' : 'good'}
        />
        <Stat
          label="Net homes, 12 months"
          value={signed(summary.net_change_12m)}
          caption={`${count(summary.new_licenses_12m)} licensed, ${count(summary.exits_12m)} ended`}
          sentiment={summary.net_change_12m < 0 ? 'bad' : 'good'}
        />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        <Card
          className="lg:col-span-3"
          title="Licensed homes over time"
          subtitle={`Homes licensed in ${summary.name} County at the end of each month.`}
        >
          <SupplyTrendChart data={data.trend} peakMonth={peakMonthOf(data)} height={260} />
        </Card>

        <Card className="lg:col-span-2" title="Renewal queues" subtitle="Open licenses in this county.">
          <ul className="space-y-2">
            {TRIAGE_TIERS.map((tier: TriageTier) => (
              <li key={tier}>
                <Link
                  to={`/renewals?county=${encodeURIComponent(summary.name)}&tier=${encodeURIComponent(tier)}`}
                  className="flex items-center justify-between gap-3 rounded-lg border border-ink-200 px-4 py-2.5 transition-colors hover:border-ink-400 hover:bg-ink-50"
                >
                  <TierBadge tier={tier} />
                  <span className="text-lg font-semibold tabular-nums text-ink-900">
                    {count(data.triage_counts[tier] ?? 0)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          <Note>
            {count(summary.expiring_90d)} of this county&rsquo;s licenses expire within 90 days.
          </Note>
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <FlowTable
          title="Where this county's children are placed"
          subtitle="Counties hosting children removed from here, busiest first."
          rows={data.sends_children_to}
          highlight={summary.name}
          emptyHint="No foster home placements recorded for this county."
        />
        <FlowTable
          title="Who this county hosts"
          subtitle="Counties whose children are placed in homes licensed here."
          rows={data.receives_children_from}
          highlight={summary.name}
          emptyHint="No children from other counties are placed here."
        />
      </div>

      <Card
        className="mt-6"
        title="Age gap in this county"
        subtitle="Children in care against homes whose stated age preference covers them."
      >
        {data.age_gap.length === 0 ? (
          <Empty title="No age breakdown available" />
        ) : (
          <>
            <AgeGapChart data={data.age_gap} height={260} />
            <Note>
              {count(summary.teens_in_care)} children aged 13 to 17 are in care from this county,
              and {count(summary.teen_homes)} local homes will take a 15-year-old.
            </Note>
          </>
        )}
      </Card>
    </>
  )
}

function peakMonthOf(data: CountyDetailData): string | null {
  if (data.trend.length === 0) return null
  return data.trend.reduce((best, point) => (point.active_homes > best.active_homes ? point : best))
    .month
}

function FlowTable({
  title,
  subtitle,
  rows,
  highlight,
  emptyHint,
}: {
  title: string
  subtitle: string
  rows: FlowRow[]
  highlight: string
  emptyHint: string
}) {
  if (rows.length === 0) {
    return (
      <Card title={title} subtitle={subtitle}>
        <Empty title="Nothing to show" hint={emptyHint} />
      </Card>
    )
  }

  const largest = Math.max(...rows.map((row) => row.placements), 1)

  return (
    <Card title={title} subtitle={subtitle}>
      <table className="w-full">
        <caption className="sr-only">{title}</caption>
        <thead>
          <tr className="border-b border-ink-100">
            <th scope="col" className="th">County</th>
            <th scope="col" className="th text-right">Placements</th>
            <th scope="col" className="th text-right">Children</th>
            <th scope="col" className="th w-1/3">Share</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-ink-50">
          {rows.map((row) => {
            const isSelf = row.county === highlight
            return (
              <tr key={row.county} className={isSelf ? 'bg-emerald-50/50' : undefined}>
                <th scope="row" className="td font-medium">
                  <Link to={`/counties/${encodeURIComponent(row.county)}`} className="link">
                    {row.county}
                  </Link>
                  {isSelf && (
                    <span className="ml-2 rounded bg-emerald-100 px-1.5 py-0.5 text-xs font-medium text-signal-routine">
                      stayed local
                    </span>
                  )}
                </th>
                <td className="td text-right">{count(row.placements)}</td>
                <td className="td text-right text-ink-500">{count(row.children)}</td>
                <td className="td">
                  <div className="flex items-center gap-2">
                    <Bar share={row.placements / largest} tone={isSelf ? 'ink' : 'warn'} />
                    <span className="w-10 shrink-0 text-right text-xs text-ink-500">
                      {percent(row.share)}
                    </span>
                  </div>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <Note>Covers foster home placements only; kinship and congregate care are excluded.</Note>
    </Card>
  )
}
