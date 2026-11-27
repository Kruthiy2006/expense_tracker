import { useState } from 'react'
import { useOutletContext, useSearchParams } from 'react-router-dom'
import BudgetPlanner from '../components/BudgetPlanner'
import MonthSelect from '../components/MonthSelect'
import ErrorState from '../components/ui/ErrorState'
import PageHeader from '../components/ui/PageHeader'
import Skeleton from '../components/ui/Skeleton'
import Toast from '../components/ui/Toast'
import useExpenseQuery from '../hooks/useExpenseQuery'
import { fetchBudget } from '../services/budget'
import { expenseErrorMessage } from '../services/expenses'
import { currentMonth, isMonthKey } from '../utils/format'

export default function BudgetPage() {
  const [params] = useSearchParams()
  const requested = params.get('month')
  const month = isMonthKey(requested) ? requested : currentMonth()
  const { refreshExpenses } = useOutletContext()
  const { data, error, isLoading, retry } = useExpenseQuery(fetchBudget, { month })
  const [saved, setSaved] = useState(null)
  const [notice, setNotice] = useState(null)
  const budget = data ?? (saved?.month === month ? saved : null)

  function savedBudget(result, message) {
    setSaved(result)
    setNotice(message)
    refreshExpenses()
  }

  return (
    <div className="space-y-5 lg:space-y-6">
      <PageHeader title="Plan your monthly budget" description="Set category allocations and see how much you’ve used."
        actions={<MonthSelect />} />
      {notice && <Toast tone="success" message={notice} onDismiss={() => setNotice(null)} />}
      {error && <ErrorState title="Could not load Budget Planner" description={expenseErrorMessage(error)} onRetry={retry} />}
      {isLoading && !budget && <div role="status" className="space-y-3">
        <span className="sr-only">Loading your budget</span><Skeleton className="h-28" /><Skeleton className="h-72" />
      </div>}
      {budget && !error && <BudgetPlanner budget={budget} key={`${budget.month}-${budget.revision}`}
        onSave={savedBudget} reload={() => { setSaved(null); retry() }} />}
    </div>
  )
}
