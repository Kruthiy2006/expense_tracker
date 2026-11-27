import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { formatCompactINR, formatINR, formatNumber } from '../utils/format'
import ChartContainer from './ui/ChartContainer'
import EmptyState from './ui/EmptyState'

const axis = { fill: 'var(--color-muted)', fontSize: 12 }

function UsageChart({ title, description, rows, tone = 'brand', emptyTitle, className = '' }) {
  const [metric, setMetric] = useState('spending')
  const amount = metric === 'spending'
  const chartData = rows.map((row) => ({ ...row, value: Number(row[metric]) }))
  return (
    <div className={`min-w-0 [&>section]:h-full ${className}`}>
      <ChartContainer title={title} description={description}
        action={<div role="group" aria-label={`${title} metric`} className="inline-flex rounded-control border border-line bg-canvas p-0.5">
          {[['spending', 'Spend'], ['count', 'Orders']].map(([key, label]) => (
            <button key={key} type="button" aria-pressed={metric === key} onClick={() => setMetric(key)}
              className={`min-h-10 rounded-control px-3 text-sm font-medium ${metric === key ? 'bg-surface text-brand-strong shadow-panel' : 'text-muted hover:text-ink'}`}>
              {label}
            </button>
          ))}
        </div>}>
        {rows.some((row) => row.count > 0) ? (
          <div className="min-w-0 px-2 pt-2 pb-4 sm:px-4">
            <ResponsiveContainer width="100%" height={195} minWidth={0}>
              <BarChart data={chartData} accessibilityLayer margin={{ top: 12, right: 12, left: 2, bottom: 4 }}>
                <CartesianGrid vertical={false} stroke="var(--color-line)" />
                <XAxis dataKey="label" tick={axis} tickLine={false} minTickGap={10} />
                <YAxis width={54} allowDecimals={amount} tick={axis} tickLine={false} axisLine={false}
                  tickFormatter={amount ? formatCompactINR : formatNumber} />
                <Tooltip formatter={(value) => amount ? [formatINR(value), 'Spending'] : [formatNumber(value), 'Orders']} />
                <Bar dataKey="value" fill={tone === 'accent' ? 'var(--color-accent)' : 'var(--color-brand-strong)'}
                  maxBarSize={42} radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
            <ul className="mx-2 mt-1 divide-y divide-line text-sm">
              {rows.map((row) => (
                <li key={row.label} className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1 py-2.5">
                  <div>
                    <p className="font-medium">{row.label}</p>
                    <p className="text-xs text-muted">{formatNumber(row.count)} {row.count === 1 ? 'order' : 'orders'}</p>
                  </div>
                  <div className="text-right">
                    <p className="font-semibold tabular-nums">{formatINR(row.spending)}</p>
                    {row.average_order_value !== null && (
                      <p className="text-xs text-muted">{formatINR(row.average_order_value)} avg.</p>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ) : <EmptyState title={emptyTitle} />}
      </ChartContainer>
    </div>
  )
}

export default function LifestyleCharts({ delivery, mealSlots }) {
  const visibleMeals = mealSlots.filter((slot) => slot.label !== 'Unspecified' || slot.count > 0)
  return (
    <div className="grid items-stretch gap-5 xl:grid-cols-2">
      <UsageChart title="Food delivery" description="Swiggy and Zomato orders." rows={delivery.food_platforms}
        emptyTitle="No food delivery orders in this period" />
      <UsageChart title="Grocery delivery" description="Blinkit, Zepto and Instamart orders." rows={delivery.grocery_platforms}
        tone="accent" emptyTitle="No grocery delivery orders in this period" />
      <UsageChart title="Meals by time of day" description="Orders and spending by recorded meal slot."
        rows={visibleMeals} className="xl:col-span-2" emptyTitle="No meal activity in this period" />
    </div>
  )
}
