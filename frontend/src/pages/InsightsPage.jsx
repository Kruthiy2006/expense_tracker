import { AlertTriangle, Bell, CircleCheck, ShieldAlert, Sparkles } from 'lucide-react'
import { useRef, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import InsightCard from '../components/InsightCard'
import Button from '../components/ui/Button'
import Card from '../components/ui/Card'
import EmptyState from '../components/ui/EmptyState'
import ErrorState from '../components/ui/ErrorState'
import PageHeader from '../components/ui/PageHeader'
import Select from '../components/ui/Select'
import Skeleton from '../components/ui/Skeleton'
import StatCard from '../components/ui/StatCard'
import Toast from '../components/ui/Toast'
import useExpenseQuery from '../hooks/useExpenseQuery'
import { expenseErrorMessage } from '../services/expenses'
import { applyCap, dismissInsight, fetchInsights } from '../services/insights'
import { formatNumber } from '../utils/format'

export default function InsightsPage() {
  const { refreshExpenses } = useOutletContext()
  const { data, error, isLoading, retry } = useExpenseQuery(fetchInsights, {})
  const [severity, setSeverity] = useState('all')
  const [tab, setTab] = useState('active')
  const [notice, setNotice] = useState('')
  const [mutationError, setMutationError] = useState(null)
  const [busy, setBusy] = useState(false)
  const writing = useRef(false)

  async function act(operation, insight, message) {
    if (writing.current) return
    writing.current = true
    setBusy(true)
    setMutationError(null)
    try {
      await operation(insight)
      setNotice(message)
      refreshExpenses()
    } catch (requestError) {
      setMutationError(requestError)
      if (requestError.status === 409) retry()
    } finally {
      writing.current = false
      setBusy(false)
    }
  }

  const visible = (data?.[tab] ?? []).filter((item) => severity === 'all' || item.severity === severity)
  return (
    <div className="space-y-5 lg:space-y-6">
      <PageHeader title="Financial insights" description="See what changed in your spending and how each recommendation was calculated." />
      {notice && <Toast tone="success" message={notice} onDismiss={() => setNotice('')} />}
      {mutationError && <ErrorState title="Could not update insight" description={expenseErrorMessage(mutationError)} />}
      {error && <ErrorState title="Could not load insights" description={expenseErrorMessage(error)} onRetry={retry} />}
      {isLoading && <div role="status"><span className="sr-only">Loading insights</span><Skeleton className="h-28" /></div>}
      {data && (
        <>
          <section aria-label="Insight summary" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard label="Active insights" icon={Bell} value={formatNumber(data.counts.active)} />
            <StatCard label="High priority" icon={ShieldAlert} tone="accent" value={formatNumber(data.counts.high)} />
            <StatCard label="Warnings" icon={AlertTriangle} value={formatNumber(data.counts.warning)} />
            <StatCard label="Resolved" icon={CircleCheck} value={formatNumber(data.counts.resolved)} />
          </section>
          <Card className="flex flex-wrap items-end justify-between gap-4 p-4">
            <div role="group" aria-label="Insight status" className="flex flex-wrap gap-2">
              {[['active', 'Active'], ['resolved', 'Resolved']].map(([key, label]) => (
                <Button key={key} variant={tab === key ? 'primary' : 'secondary'} aria-pressed={tab === key} onClick={() => setTab(key)}>
                  {label}
                </Button>
              ))}
            </div>
            <Select label="Severity" value={severity} onChange={(event) => setSeverity(event.target.value)}>
              <option value="all">All severities</option>
              <option value="high">High priority</option>
              <option value="warning">Warning</option>
              <option value="info">Informational</option>
            </Select>
          </Card>
          {visible.length ? (
            <section aria-label="Recommendations" className="grid items-start gap-4 xl:grid-cols-2">
              {visible.map((insight) => (
                <InsightCard key={insight.id} insight={insight} busy={busy}
                  onApply={(row) => act(applyCap, row, 'Weekly food delivery cap saved in Budget Planner.')}
                  onDismiss={(row) => act(dismissInsight, row, 'Insight dismissed.')} />
              ))}
            </section>
          ) : (
            <Card><EmptyState icon={Sparkles}
              title={severity !== 'all' ? 'No insights match this severity' : tab === 'active' ? 'No active insights' : 'No resolved insights yet'}
              description={tab === 'active' ? 'Insights appear as your recorded spending and budget change.' : 'Applied, dismissed, and expired recommendations appear here.'}
              action={severity !== 'all' ? <Button variant="secondary" onClick={() => setSeverity('all')}>Show all severities</Button> : undefined} />
            </Card>
          )}
        </>
      )}
    </div>
  )
}
