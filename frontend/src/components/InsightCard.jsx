import { AlertCircle, CircleCheck, Info, Lightbulb } from 'lucide-react'
import { formatINR } from '../utils/format'
import Button from './ui/Button'
import Card from './ui/Card'

const severities = {
  info: { label: 'Informational', icon: Info, tone: 'bg-accent-soft text-accent' },
  warning: { label: 'Warning', icon: AlertCircle, tone: 'bg-amber-50 text-amber-950' },
  high: { label: 'High priority', icon: AlertCircle, tone: 'bg-red-50 text-red-800' },
}
const states = { resolved: 'Resolved', dismissed: 'Dismissed', applied: 'Applied' }

export function SeverityBadge({ level }) {
  const { label, icon: Icon, tone } = severities[level]
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-control px-2.5 py-1 text-xs font-semibold ${tone}`}>
      <Icon aria-hidden="true" className="size-3.5" />{label}
    </span>
  )
}

export default function InsightCard({ insight, busy, onApply, onDismiss }) {
  const active = insight.status === 'active'
  const actionable = active && insight.action?.type === 'set_weekly_food_delivery_cap'
  return (
    <Card as="article" className="min-w-0 space-y-3 p-4 sm:p-5">
      <div className="flex flex-wrap items-center gap-2">
        <SeverityBadge level={insight.severity} />
        {!active && <span className="inline-flex items-center gap-1.5 rounded-control bg-canvas px-2.5 py-1 text-xs font-semibold text-muted">
          <CircleCheck aria-hidden="true" className="size-3.5" />{states[insight.status]}
        </span>}
      </div>
      <div>
        <h3 className="font-semibold">{insight.title}</h3>
        <p className="mt-1 text-sm leading-relaxed text-muted [overflow-wrap:anywhere]">{insight.description}</p>
      </div>
      {insight.potential_savings !== null && (
        <p className="flex flex-wrap items-center gap-2 rounded-control bg-brand-soft px-3 py-2 text-sm font-medium text-brand-strong">
          <Lightbulb aria-hidden="true" className="size-4" /> Estimated savings {formatINR(insight.potential_savings)}
        </p>
      )}
      <details className="rounded-control border border-line bg-canvas px-3 text-sm">
        <summary className="cursor-pointer rounded-control py-2 font-medium">How this was calculated</summary>
        <p className="pb-3 leading-relaxed text-muted [overflow-wrap:anywhere]">{insight.calculation}</p>
      </details>
      {active && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
          {actionable && (
            <div className="flex flex-wrap items-center gap-3">
              <p className="text-sm font-medium">Weekly cap {formatINR(insight.action.amount)}</p>
              <Button disabled={busy} onClick={() => onApply(insight)}>1-Click Apply Cap</Button>
            </div>
          )}
          <Button variant="ghost" disabled={busy} onClick={() => onDismiss(insight)}>Dismiss</Button>
        </div>
      )}
    </Card>
  )
}
