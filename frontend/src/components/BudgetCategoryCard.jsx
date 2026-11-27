import { CircleAlert } from 'lucide-react'
import { useId } from 'react'
import { formatINR, formatNumber } from '../utils/format'
import Card from './ui/Card'
import Input from './ui/Input'
import ProgressBar from './ui/ProgressBar'

export function BudgetProgress({ allocated, spent, percent, overspent }) {
  const value = overspent ? 100 : Number(percent ?? 0)
  return (
    <div className={overspent ? '[&_.progress-track::-webkit-progress-value]:bg-red-600 [&_.progress-track::-moz-progress-bar]:bg-red-600' : ''}>
      <ProgressBar label="Utilisation" value={value} valueLabel={percent === null ? '—' : `${formatNumber(percent)}%`} />
      <div className="mt-2 flex flex-wrap justify-between gap-2 text-xs text-muted">
        <span>Actual {formatINR(spent)}</span><span>Allocated {formatINR(allocated)}</span>
      </div>
    </div>
  )
}

export default function BudgetCategoryCard({ category, income, value, invalid, onChange, disabled }) {
  const id = useId()
  const amount = Number(value)
  const slider = Number.isFinite(amount) ? Math.max(0, Math.min(Number(income), amount)) : 0

  return (
    <Card as="section" className="space-y-4 p-4 sm:p-5" aria-labelledby={`${id}-name`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 id={`${id}-name`} className="font-semibold">{category.category}</h3>
          <p className={`mt-1 text-sm ${category.is_overspent ? 'font-semibold text-red-800' : 'text-muted'}`}>
            {formatINR(category.remaining_amount)} remaining
          </p>
        </div>
        {category.is_overspent && <span className="inline-flex items-center gap-1.5 rounded-control bg-red-50 px-2.5 py-1 text-xs font-semibold text-red-800">
          <CircleAlert aria-hidden="true" className="size-3.5" /> Over budget
        </span>}
      </div>
      <BudgetProgress allocated={category.allocated_amount} spent={category.used_amount}
        percent={category.utilisation_percent} overspent={category.is_overspent} />
      <div className="grid items-end gap-3 sm:grid-cols-[minmax(0,8rem)_minmax(0,1fr)]">
        <Input label="Allocation (INR)" aria-label={`Allocation (INR) for ${category.category}`}
          value={value} inputMode="decimal" maxLength={15} disabled={disabled}
          error={invalid ? 'Enter a valid amount.' : undefined}
          onChange={(event) => onChange(event.target.value)} />
        <div className="grid gap-2 py-1">
          <label htmlFor={`${id}-slider`} className="sr-only">{category.category} allocation slider</label>
          <input id={`${id}-slider`} type="range" min="0" max={income} step="any" value={slider}
            disabled={disabled || Number(income) === 0} className="h-9 w-full accent-brand-strong"
            onChange={(event) => onChange(Number(event.target.value).toFixed(2))} />
        </div>
      </div>
    </Card>
  )
}
