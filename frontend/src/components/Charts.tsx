/**
 * Charts.
 *
 * Three rules applied throughout: the y-axis starts at zero unless the chart is
 * explicitly a ratio, color is never the only thing carrying meaning, and
 * every series is also available as a number in a nearby table. Staff will
 * screenshot these into emails, so they have to read correctly on their own.
 */

import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  ReferenceDot,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { AgeGapRow, TrendPoint } from '../api/types'
import { count, decimal, monthLabel } from '../lib/format'

const AXIS = { stroke: '#7799aa', fontSize: 12 } as const
const GRID = '#e9eef1'

function tooltipNumber(value: unknown): number {
  const scalar = Array.isArray(value) ? value[0] : value
  const parsed = Number(scalar)
  return Number.isFinite(parsed) ? parsed : 0
}

function tooltipText(value: unknown): string {
  return value === null || value === undefined ? '' : String(value)
}

const TOOLTIP_STYLE = {
  contentStyle: {
    borderRadius: 10,
    border: '1px solid #cfdae1',
    boxShadow: '0 4px 12px rgba(16,24,40,.08)',
    fontSize: 13,
  },
  labelStyle: { color: '#334654', fontWeight: 600, marginBottom: 4 },
} as const

interface SupplyTrendProps {
  data: TrendPoint[]
  peakMonth?: string | null
  height?: number
}

/** Licensed homes on the last day of each month, with the peak called out. */
export function SupplyTrendChart({ data, peakMonth, height = 280 }: SupplyTrendProps) {
  const peak = peakMonth ? data.find((point) => point.month === peakMonth) : undefined

  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="supplyFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#446478" stopOpacity={0.28} />
            <stop offset="100%" stopColor="#446478" stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="month" tickFormatter={monthLabel} tick={AXIS} tickLine={false} axisLine={false} minTickGap={28} />
        <YAxis tick={AXIS} tickLine={false} axisLine={false} width={52} tickFormatter={count} />
        <Tooltip
          {...TOOLTIP_STYLE}
          labelFormatter={(label) => monthLabel(tooltipText(label))}
          formatter={(value) => [count(tooltipNumber(value)), 'Licensed homes']}
        />
        <Area
          type="monotone"
          dataKey="active_homes"
          stroke="#334654"
          strokeWidth={2}
          fill="url(#supplyFill)"
        />
        {peak && (
          <ReferenceDot
            x={peak.month}
            y={peak.active_homes}
            r={4}
            fill="#b42318"
            stroke="#fff"
            strokeWidth={2}
          />
        )}
      </AreaChart>
    </ResponsiveContainer>
  )
}

/** New licenses against exits, month by month. */
export function FlowChart({ data, height = 240 }: { data: TrendPoint[]; height?: number }) {
  const shaped = data.map((point) => ({ ...point, exits: -point.exits }))

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={shaped} margin={{ top: 8, right: 16, left: 0, bottom: 0 }} stackOffset="sign">
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="month" tickFormatter={monthLabel} tick={AXIS} tickLine={false} axisLine={false} minTickGap={28} />
        <YAxis tick={AXIS} tickLine={false} axisLine={false} width={52} tickFormatter={(value: number) => count(Math.abs(value))} />
        <Tooltip
          {...TOOLTIP_STYLE}
          labelFormatter={(label) => monthLabel(tooltipText(label))}
          formatter={(value, name) => [
            count(Math.abs(tooltipNumber(value))),
            name === 'new_licenses' ? 'Newly licensed' : 'Licenses ended',
          ]}
        />
        <Legend
          formatter={(value) => (value === 'new_licenses' ? 'Newly licensed' : 'Licenses ended')}
          wrapperStyle={{ fontSize: 13, paddingTop: 8 }}
        />
        <Bar dataKey="new_licenses" fill="#067647" radius={[3, 3, 0, 0]} stackId="flow" />
        <Bar dataKey="exits" fill="#b42318" radius={[0, 0, 3, 3]} stackId="flow" />
        <Line type="monotone" dataKey={() => 0} stroke="#7799aa" dot={false} legendType="none" />
      </BarChart>
    </ResponsiveContainer>
  )
}

/**
 * Children in care against homes willing to take that age.
 *
 * Plotted as a paired bar rather than a ratio because the two counts are what
 * a recruitment lead needs; the ratio is shown in the table beneath.
 */
export function AgeGapChart({ data, height = 300 }: { data: AgeGapRow[]; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }} barGap={2}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis
          dataKey="age"
          tick={AXIS}
          tickLine={false}
          axisLine={false}
          label={{ value: 'Age of child', position: 'insideBottom', offset: -2, fontSize: 12, fill: '#7799aa' }}
          height={44}
        />
        <YAxis tick={AXIS} tickLine={false} axisLine={false} width={52} tickFormatter={count} />
        <Tooltip
          {...TOOLTIP_STYLE}
          labelFormatter={(age) => `Age ${tooltipText(age)}`}
          formatter={(value, name) => [
            count(tooltipNumber(value)),
            name === 'children_in_care' ? 'Children in care' : 'Homes accepting this age',
          ]}
        />
        <Legend
          formatter={(value) => (value === 'children_in_care' ? 'Children in care' : 'Homes accepting this age')}
          wrapperStyle={{ fontSize: 13, paddingTop: 8 }}
        />
        <Bar dataKey="homes_accepting" fill="#a7bcc8" radius={[3, 3, 0, 0]} />
        <Bar dataKey="children_in_care" fill="#334654" radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

/** Pressure per age: children in care divided by homes accepting that age. */
export function AgePressureChart({ data, height = 220 }: { data: AgeGapRow[]; height?: number }) {
  const shaped = data.map((row) => ({ age: row.age, load: row.children_per_home ?? 0 }))
  const worst = Math.max(...shaped.map((row) => row.load), 0)

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={shaped} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="age" tick={AXIS} tickLine={false} axisLine={false} />
        <YAxis tick={AXIS} tickLine={false} axisLine={false} width={52} tickFormatter={(v: number) => decimal(v, 1)} />
        <Tooltip
          {...TOOLTIP_STYLE}
          labelFormatter={(age) => `Age ${tooltipText(age)}`}
          formatter={(value) => [
            decimal(tooltipNumber(value), 2),
            'Children per accepting home',
          ]}
        />
        <Bar dataKey="load" radius={[3, 3, 0, 0]}>
          {shaped.map((row) => (
            <Cell
              key={row.age}
              // Shade by severity so the gradient is visible without reading the axis,
              // while the axis still carries the actual value.
              fill={worst > 0 && row.load >= worst * 0.66 ? '#b42318' : row.load >= worst * 0.33 ? '#b54708' : '#7799aa'}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}
