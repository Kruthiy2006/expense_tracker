import { CalendarDays, Scale } from 'lucide-react'
import { formatINR, formatNumber } from '../utils/format'
import Card from './ui/Card'
import DataTable from './ui/DataTable'
import EmptyState from './ui/EmptyState'

const segments = [
  { key: 'food_delivery', label: 'Food delivery' },
  { key: 'grocery_delivery', label: 'Grocery delivery' },
  { key: 'other_expenses', label: 'Other expenses' },
]

function SpendingCell({ usage, peak }) {
  const amount = Number(usage.spending)
  const shade = amount > 0 ? 9 + amount * 20 / peak : 0
  return (
    <div className="rounded-control py-2 text-center" style={{
      background: shade ? `color-mix(in srgb, var(--color-brand) ${shade}%, white)` : 'var(--color-canvas)',
    }}>
      <p className="font-medium tabular-nums">{formatINR(usage.spending)}</p>
      <p className="mt-0.5 text-xs text-muted">{formatNumber(usage.count)} {usage.count === 1 ? 'purchase' : 'purchases'}</p>
    </div>
  )
}

function WeekdayHeatmap({ days }) {
  const peak = Math.max(0, ...days.flatMap((day) => segments.map(({ key }) => Number(day[key].spending))))
  const columns = [
    {
      key: 'weekday', label: 'Day',
      render: (day) => <span className="font-medium">{day.weekday}</span>,
    },
    ...segments.map(({ key, label }) => ({
      key, label, className: 'min-w-28 px-2! text-center',
      render: (day) => <SpendingCell usage={day[key]} peak={peak} />,
    })),
  ]
  const hasPurchases = days.some((day) => day.total.count > 0)
  return (
    <Card as="section">
      <div className="px-5 py-4">
        <h3 className="font-semibold">Day-of-week spending</h3>
        <p className="mt-1 text-sm text-muted">Darker cells indicate higher spending in the selected period.</p>
      </div>
      {hasPurchases ? (
        <DataTable caption="Day-of-week spending heatmap" columns={columns} rows={days} getRowKey={(day) => day.weekday} />
      ) : <EmptyState icon={CalendarDays} title="No purchases in this period" />}
    </Card>
  )
}

function ExpenseSplit({ groups }) {
  const tones = ['bg-brand-strong', 'bg-accent']
  const hasSpend = groups.some((group) => group.spending_percent !== null)
  return (
    <Card as="section" className="p-5">
      <h3 className="font-semibold">Essential vs discretionary</h3>
      <p className="mt-1 text-sm text-muted">Share of consumption spending.</p>
      {hasSpend ? (
        <>
          <div className="mt-5 flex h-3 overflow-hidden rounded-full bg-line" aria-hidden="true">
            {groups.map((group, index) => (
              <span key={group.label} className={tones[index]} style={{ width: `${group.spending_percent}%` }} />
            ))}
          </div>
          <ul className="mt-4 grid gap-3 sm:grid-cols-2">
            {groups.map((group, index) => (
              <li key={group.label} className="rounded-control border border-line bg-canvas p-3">
                <p className="flex items-center gap-2 text-sm font-medium">
                  <span aria-hidden="true" className={`size-2.5 rounded-full ${tones[index]}`} />{group.label}
                </p>
                <p className="mt-1 font-semibold">{formatNumber(group.spending_percent)}%</p>
                <p className="mt-1 text-sm text-muted">{formatINR(group.spending)} · {formatNumber(group.count)} purchases</p>
              </li>
            ))}
          </ul>
        </>
      ) : <EmptyState icon={Scale} title="No spending to split in this period" />}
    </Card>
  )
}

export default function LifestylePatterns({ weekdays, expenseSplit }) {
  return (
    <>
      <WeekdayHeatmap days={weekdays} />
      <ExpenseSplit groups={expenseSplit} />
    </>
  )
}
