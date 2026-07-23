/**
 * Recruitment targeting.
 *
 * Answers two questions in order: which ages the state cannot place, and which
 * counties that shortage actually bites in. The age chart comes first because
 * the age gap is the larger and less obvious finding — a county lead already
 * knows their own caseload, but few would guess that a seventeen-year-old has
 * roughly a tenth of the options an infant does.
 */

import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useApi, toQuery } from '../api/client'
import type { RecruitmentSummary, RecruitmentTarget } from '../api/types'
import { AgeGapChart, AgePressureChart } from '../components/Charts'
import { Bar, Card, Empty, ErrorState, Loading, Note, PageHeader, Stat } from '../components/Primitives'
import { ageRange, count, decimal, downloadCsv, percent, signed, toCsv } from '../lib/format'

export function Recruitment() {
  const [limit, setLimit] = useState(20)
  const query = useMemo(() => toQuery({ limit, min_children: 10 }), [limit])
  const { data, error, loading, reload } = useApi<RecruitmentSummary>(`/api/recruitment${query}`)

  if (loading) return <Loading label="Working out where homes are needed" />
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (!data) return null

  const gap = data.statewide_age_gap
  const infants = gap.find((row) => row.age === 0)
  const oldest = gap.find((row) => row.age === 17)
  const teenSpread =
    infants?.children_per_home && oldest?.children_per_home
      ? oldest.children_per_home / infants.children_per_home
      : null

  const exportTargets = () =>
    downloadCsv(
      `recruitment-targets-${new Date().toISOString().slice(0, 10)}.csv`,
      toCsv(
        ['County', 'Age band', 'Children in care', 'Homes accepting', 'Children per home',
         'Homes needed to reach statewide load', 'Placed in home county', 'Net change last 12 months'],
        data.targets.map((target) => [
          target.county,
          `${target.age_from}-${target.age_to}`,
          target.children_in_care,
          target.homes_accepting,
          decimal(target.children_per_home, 2),
          target.homes_needed,
          percent(target.in_county_rate),
          target.net_change_12m,
        ]),
      ),
    )

  return (
    <>
      <PageHeader
        title="Where to recruit"
        lede="Recruitment adds capacity only where the capacity is missing. This page separates the two things that determine that: the age of the children waiting, and the county they were removed from."
        actions={
          <button type="button" className="btn" onClick={exportTargets} disabled={!data.targets.length}>
            Export targets (CSV)
          </button>
        }
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <Stat
          label="Homes that will take a newborn"
          value={count(infants?.homes_accepting)}
          caption={`${count(infants?.children_in_care)} children aged under 1 in care`}
        />
        <Stat
          label="Homes that will take a 17-year-old"
          value={count(oldest?.homes_accepting)}
          caption={`${count(oldest?.children_in_care)} 17-year-olds in care`}
          sentiment="bad"
        />
        <Stat
          label="How much harder teens are to place"
          value={teenSpread ? `${decimal(teenSpread, 0)}×` : '—'}
          caption="Children competing for each willing home, age 17 against age 0"
          sentiment="warn"
        />
      </div>

      <Card
        className="mt-6"
        title="The age gap"
        subtitle="Children in care today against the number of licensed homes whose stated age preference covers them."
      >
        <AgeGapChart data={gap} />
        <Note>
          Supply and demand run in opposite directions. Homes willing to take young children
          outnumber the young children in care; from about age eleven the lines cross and keep
          diverging. Recruiting homes that will take teenagers is worth several times as much
          placement capacity as recruiting homes overall.
        </Note>
      </Card>

      <Card
        className="mt-6"
        title="Pressure by age"
        subtitle="Children in care for each home willing to take that age. Higher bars are harder to place."
      >
        <AgePressureChart data={gap} />
      </Card>

      <Card
        className="mt-6"
        title="County targets"
        subtitle="Ranked by how many additional homes it would take to bring the county in line with the statewide load for that age band."
        actions={
          <label className="flex items-center gap-2 text-sm text-ink-600">
            Show
            <select
              className="field w-auto py-1.5"
              value={limit}
              onChange={(event) => setLimit(Number(event.target.value))}
            >
              {[10, 20, 40, 60].map((option) => (
                <option key={option} value={option}>{option}</option>
              ))}
            </select>
          </label>
        }
      >
        {data.targets.length === 0 ? (
          <Empty title="No county has a measurable shortfall" />
        ) : (
          <TargetsTable targets={data.targets} />
        )}
        <Note>
          <strong>Homes needed</strong> is a planning figure, not a forecast: it is the number of
          extra homes accepting that age band which would bring the county down to the statewide
          load for the same band ({Object.entries(data.benchmark_children_per_home)
            .map(([band, value]) => `${band.toLowerCase()}, ${decimal(value, 2)} children per home`)
            .join('; ')}). It assumes nothing about how quickly a home can be recruited.
        </Note>
      </Card>
    </>
  )
}

function TargetsTable({ targets }: { targets: RecruitmentTarget[] }) {
  const worst = Math.max(...targets.map((target) => target.homes_needed), 1)

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[52rem]">
        <caption className="sr-only">Counties ranked by additional homes needed</caption>
        <thead>
          <tr className="border-b border-ink-200">
            <th scope="col" className="th">County</th>
            <th scope="col" className="th">Age band</th>
            <th scope="col" className="th text-right">Children in care</th>
            <th scope="col" className="th text-right">Homes accepting</th>
            <th scope="col" className="th text-right">Children per home</th>
            <th scope="col" className="th text-right">Placed in county</th>
            <th scope="col" className="th text-right">Homes, last 12 months</th>
            <th scope="col" className="th w-40">Homes needed</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-ink-100">
          {targets.map((target) => (
            <tr key={`${target.county}-${target.age_from}`} className="hover:bg-ink-50">
              <th scope="row" className="td font-medium">
                <Link to={`/counties/${encodeURIComponent(target.county)}`} className="link">
                  {target.county}
                </Link>
              </th>
              <td className="td text-ink-600">{ageRange(target.age_from, target.age_to)}</td>
              <td className="td text-right">{count(target.children_in_care)}</td>
              <td className="td text-right">{count(target.homes_accepting)}</td>
              <td className="td text-right font-semibold">{decimal(target.children_per_home, 2)}</td>
              <td className="td text-right">{percent(target.in_county_rate)}</td>
              <td
                className={`td text-right ${target.net_change_12m < 0 ? 'text-signal-act' : 'text-signal-routine'}`}
              >
                {signed(target.net_change_12m)}
              </td>
              <td className="td">
                <div className="flex items-center gap-2">
                  <Bar share={target.homes_needed / worst} tone="warn" />
                  <span className="w-10 shrink-0 text-right font-semibold">{count(target.homes_needed)}</span>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
