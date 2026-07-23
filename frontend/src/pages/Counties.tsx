/**
 * County league table.
 *
 * Sortable rather than pre-ranked: a recruitment lead, a licensing supervisor
 * and a regional director are each looking for a different column, and guessing
 * which one on their behalf would be wrong two times in three.
 */

import { useMemo } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useApi, toQuery } from '../api/client'
import type { CountySummary } from '../api/types'
import { Card, Empty, ErrorState, Loading, Note, PageHeader } from '../components/Primitives'
import { count, decimal, downloadCsv, percent, percentPoints, signed, toCsv } from '../lib/format'

interface Column {
  key: string
  label: string
  hint: string
  align: 'left' | 'right'
  render: (county: CountySummary) => React.ReactNode
  tone?: (county: CountySummary) => string
}

const COLUMNS: Column[] = [
  {
    key: 'open_homes',
    label: 'Licensed homes',
    hint: 'Homes with a valid license today',
    align: 'right',
    render: (county) => count(county.open_homes),
  },
  {
    key: 'children_in_care',
    label: 'Children in care',
    hint: 'Children removed from this county who are still in care',
    align: 'right',
    render: (county) => count(county.children_in_care),
  },
  {
    key: 'children_per_open_home',
    label: 'Children per home',
    hint: 'Children in care divided by licensed homes',
    align: 'right',
    render: (county) => decimal(county.children_per_open_home, 1),
    tone: (county) => ((county.children_per_open_home ?? 0) >= 5 ? 'text-signal-act font-semibold' : ''),
  },
  {
    key: 'in_county_rate',
    label: 'Placed in county',
    hint: 'Share of this county’s foster home placements that stayed in the county',
    align: 'right',
    render: (county) => percent(county.in_county_rate),
    tone: (county) => ((county.in_county_rate ?? 1) < 0.25 ? 'text-signal-act font-semibold' : ''),
  },
  {
    key: 'net_change_12m',
    label: 'Net homes, 12 months',
    hint: 'Newly licensed homes minus licenses ended',
    align: 'right',
    render: (county) => signed(county.net_change_12m),
    tone: (county) => (county.net_change_12m < 0 ? 'text-signal-act' : 'text-signal-routine'),
  },
  {
    key: 'change_from_peak_pct',
    label: 'Against peak',
    hint: 'Change in licensed homes since this county’s highest month',
    align: 'right',
    render: (county) => percentPoints(county.change_from_peak_pct),
    tone: (county) => ((county.change_from_peak_pct ?? 0) <= -25 ? 'text-signal-act' : ''),
  },
  {
    key: 'act_now_homes',
    label: 'Act now',
    hint: 'Homes expiring within 90 days that have stopped taking placements',
    align: 'right',
    render: (county) => count(county.act_now_homes),
    tone: (county) => (county.act_now_homes > 0 ? 'font-semibold' : 'text-ink-400'),
  },
  {
    key: 'teens_in_care',
    label: 'Teens in care',
    hint: 'Children aged 13 to 17 still in care',
    align: 'right',
    render: (county) => count(county.teens_in_care),
  },
]

const SORT_KEYS = new Set(['name', ...COLUMNS.map(({ key }) => key)])

export function Counties() {
  const [params, setParams] = useSearchParams()
  const requestedSort = params.get('sort')
  const sort = requestedSort && SORT_KEYS.has(requestedSort) ? requestedSort : 'children_in_care'
  const order = params.get('order') === 'asc' ? 'asc' : 'desc'

  const query = useMemo(() => toQuery({ sort, order }), [sort, order])
  const { data, error, loading, reload } = useApi<CountySummary[]>(`/api/counties${query}`)

  const sortBy = (key: string) => {
    const next = new URLSearchParams(params)
    next.set('sort', key)
    // Re-clicking the active column flips direction; a new column starts
    // descending, which is what someone looking for "the worst" expects.
    next.set('order', sort === key && order === 'desc' ? 'asc' : 'desc')
    setParams(next, { replace: true })
  }

  const exportCsv = () => {
    if (!data) return
    downloadCsv(
      `counties-${new Date().toISOString().slice(0, 10)}.csv`,
      toCsv(
        ['County', 'Licensed homes', 'Children in care', 'Children per home', 'Placed in county',
         'Net homes 12 months', 'Against peak', 'Act now homes', 'Teens in care', 'Homes taking teens'],
        data.map((county) => [
          county.name, county.open_homes, county.children_in_care,
          decimal(county.children_per_open_home, 2), percent(county.in_county_rate),
          county.net_change_12m, percentPoints(county.change_from_peak_pct),
          county.act_now_homes, county.teens_in_care, county.teen_homes,
        ]),
      ),
    )
  }

  return (
    <>
      <PageHeader
        title="Counties"
        lede="Every county with children in care or licensed homes. Select any column heading to re-rank the table, or a county name for the full picture."
        actions={
          <button type="button" className="btn" onClick={exportCsv} disabled={!data?.length}>
            Export (CSV)
          </button>
        }
      />

      {loading && <Loading label="Loading counties" />}
      {error && <ErrorState message={error} onRetry={reload} />}

      {data && !loading && (
        <Card>
          {data.length === 0 ? (
            <Empty title="No counties to show" />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[60rem]">
                <caption className="sr-only">
                  Counties ranked by {sort.replace(/_/g, ' ')}, {order === 'desc' ? 'highest' : 'lowest'} first
                </caption>
                <thead>
                  <tr className="border-b border-ink-200">
                    <th
                      scope="col"
                      className="th"
                      aria-sort={sort === 'name' ? (order === 'desc' ? 'descending' : 'ascending') : 'none'}
                    >
                      <SortButton label="County" active={sort === 'name'} order={order} onClick={() => sortBy('name')} />
                    </th>
                    {COLUMNS.map((column) => (
                      <th
                        key={column.key}
                        scope="col"
                        className="th text-right"
                        title={column.hint}
                        aria-sort={
                          sort === column.key
                            ? (order === 'desc' ? 'descending' : 'ascending')
                            : 'none'
                        }
                      >
                        <SortButton
                          label={column.label}
                          active={sort === column.key}
                          order={order}
                          onClick={() => sortBy(column.key)}
                          align="right"
                        />
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {data.map((county) => (
                    <tr key={county.name} className="hover:bg-ink-50">
                      <th scope="row" className="td font-medium">
                        <Link to={`/counties/${encodeURIComponent(county.name)}`} className="link">
                          {county.name}
                        </Link>
                      </th>
                      {COLUMNS.map((column) => (
                        <td key={column.key} className={`td text-right ${column.tone?.(county) ?? ''}`}>
                          {column.render(county)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Note>
            Children are counted against the county they were removed from, homes against the county
            they are licensed in. A county can therefore show more homes than children — it is
            hosting children removed from elsewhere.
          </Note>
        </Card>
      )}
    </>
  )
}

function SortButton({
  label,
  active,
  order,
  onClick,
  align = 'left',
}: {
  label: string
  active: boolean
  order: 'asc' | 'desc'
  onClick: () => void
  align?: 'left' | 'right'
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex w-full items-center gap-1 rounded text-xs font-semibold uppercase tracking-wide transition-colors hover:text-ink-800 ${
        align === 'right' ? 'justify-end' : ''
      } ${active ? 'text-ink-900' : 'text-ink-500'}`}
    >
      {label}
      <span aria-hidden="true" className={active ? 'opacity-100' : 'opacity-0'}>
        {order === 'desc' ? '↓' : '↑'}
      </span>
    </button>
  )
}
