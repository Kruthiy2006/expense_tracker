import { ChartNoAxesColumnIncreasing, ChartPie, Store } from 'lucide-react'
import { useState } from 'react'
import {
  Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { formatCompactINR, formatDate, formatINR, formatMonth } from '../utils/format'
import ChartContainer from './ui/ChartContainer'
import EmptyState from './ui/EmptyState'

const palette = ['var(--color-brand)', 'var(--color-accent)', '#0284c7', '#c2410c', '#7e22ce', '#475569']
const axis = { fill: 'var(--color-muted)', fontSize: 12 }
const tooltip = {
  formatter: (value) => [formatINR(value), 'Spending'],
  contentStyle: { borderColor: 'var(--color-line)', borderRadius: 'var(--radius-control)' },
}

function TrendChart({ weekly, monthly, hasSpending }) {
  const [view, setView] = useState('weekly')
  const rows = (view === 'weekly' ? weekly : monthly).map((entry) => ({
    ...entry, amount: Number(entry.amount),
    label: view === 'weekly' ? formatDate(entry.start_date).split(' ').slice(0, 2).join(' ') : formatMonth(entry.start_date.slice(0, 7)),
  }))
  return (
    <ChartContainer
      title="Spending over time"
      description="Consumption expenses in the selected period."
      action={<div role="group" aria-label="Spending trend interval" className="inline-flex rounded-control border border-line bg-canvas p-0.5">
        {[['weekly', 'Weekly'], ['monthly', 'Monthly']].map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={view === key}
            onClick={() => setView(key)}
            className={`min-h-10 rounded-control px-3 text-sm font-medium ${view === key ? 'bg-surface text-brand-strong shadow-panel' : 'text-muted hover:text-ink'}`}
          >{label}</button>
        ))}
      </div>}
    >
      {hasSpending ? (
        <div className="min-w-0 px-2 py-3 sm:px-3">
          <ResponsiveContainer width="100%" height={245} minWidth={0}>
            <LineChart data={rows} margin={{ top: 12, right: 15, left: 0, bottom: 4 }} accessibilityLayer>
              <CartesianGrid stroke="var(--color-line)" vertical={false} />
              <XAxis dataKey="label" tick={axis} tickLine={false} minTickGap={24} />
              <YAxis width={56} tick={axis} tickLine={false} axisLine={false} tickFormatter={formatCompactINR} />
              <Tooltip {...tooltip} labelFormatter={(_, payload) => {
                const entry = payload?.[0]?.payload
                return entry ? `${formatDate(entry.start_date)} – ${formatDate(entry.end_date)}` : ''
              }} />
              <Line type="linear" dataKey="amount" stroke="var(--color-brand-strong)" strokeWidth={2.5}
                dot={{ r: 3 }} activeDot={{ r: 5 }} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : <EmptyState icon={ChartNoAxesColumnIncreasing} title="No consumption spending in this period" />}
    </ChartContainer>
  )
}

function CategoryChart({ groups }) {
  const rows = groups.map((row) => ({ ...row, amount: Number(row.amount) }))
  return (
    <ChartContainer title="Category breakdown" description="How your spending is distributed.">
      {rows.length ? (
        <div className="min-w-0 px-4 pb-4">
          <ResponsiveContainer width="100%" height={190} minWidth={0}>
            <PieChart accessibilityLayer>
              <Pie data={rows} dataKey="amount" nameKey="name" innerRadius={51} outerRadius={78}
                paddingAngle={groups.length > 1 ? 2 : 0} isAnimationActive={false}>
                {rows.map((row, index) => <Cell key={row.name} fill={palette[index % palette.length]} />)}
              </Pie>
              <Tooltip {...tooltip} />
            </PieChart>
          </ResponsiveContainer>
          <ul className="space-y-2 text-sm">
            {groups.map((group, index) => (
              <li key={group.name} className="flex justify-between gap-3">
                <span className="flex min-w-0 items-center gap-2 text-muted">
                  <span aria-hidden="true" className="size-2.5 shrink-0 rounded-full" style={{ background: palette[index % palette.length] }} />
                  <span className="break-words">{group.name}</span>
                </span>
                <span className="shrink-0 font-medium tabular-nums">{formatINR(group.amount)}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : <EmptyState icon={ChartPie} title="No categories to compare" />}
    </ChartContainer>
  )
}

function MerchantsChart({ groups }) {
  const rows = groups.map((row) => ({ ...row, amount: Number(row.amount) }))
  return (
    <ChartContainer title="Top merchants" description="Merchants ranked by consumption spending.">
      {rows.length ? (
        <div className="min-w-0 px-2 py-2">
          <ResponsiveContainer width="100%" height={235} minWidth={0}>
            <BarChart data={rows} layout="vertical" margin={{ left: 5, right: 18, top: 8, bottom: 0 }} accessibilityLayer>
              <CartesianGrid stroke="var(--color-line)" horizontal={false} />
              <XAxis type="number" tick={axis} tickLine={false} tickFormatter={formatCompactINR} />
              <YAxis type="category" width={105} dataKey="name" tick={axis} tickLine={false} axisLine={false}
                tickFormatter={(name) => name.length > 15 ? `${name.slice(0, 14)}…` : name} />
              <Tooltip {...tooltip} />
              <Bar dataKey="amount" fill="var(--color-accent)" barSize={19} radius={[0, 4, 4, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
          <details className="mx-3 mb-2 rounded-control text-sm">
            <summary className="cursor-pointer font-medium text-muted">Merchant totals</summary>
            <ul className="mt-3 space-y-2">
              {groups.map((row) => (
                <li key={row.name} className="flex justify-between gap-3">
                  <span className="min-w-0 break-words">{row.name}</span><span className="shrink-0 tabular-nums">{formatINR(row.amount)}</span>
                </li>
              ))}
            </ul>
          </details>
        </div>
      ) : <EmptyState icon={Store} title="No merchants to compare" />}
    </ChartContainer>
  )
}

export default function ExpenseCharts({ dashboard }) {
  const { weekly_trend, monthly_trend, category_spending, top_merchants } = dashboard
  return (
    <>
      <TrendChart weekly={weekly_trend} monthly={monthly_trend} hasSpending={category_spending.length > 0} />
      <div className="grid gap-5 xl:grid-cols-2">
        <CategoryChart groups={category_spending} />
        <MerchantsChart groups={top_merchants} />
      </div>
    </>
  )
}
