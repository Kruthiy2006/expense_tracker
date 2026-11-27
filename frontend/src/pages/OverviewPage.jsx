import { ArrowDownToLine, ChartNoAxesColumnIncreasing, Landmark, PiggyBank, Wallet } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { useSearchParams } from 'react-router-dom'
import PeriodPicker from '../components/PeriodPicker'
import RecentInsights from '../components/RecentInsights'
import TransactionTable from '../components/TransactionTable'
import WorkspaceLink from '../components/WorkspaceLink'
import { buttonStyles } from '../components/ui/Button'
import Card from '../components/ui/Card'
import EmptyState from '../components/ui/EmptyState'
import ErrorState from '../components/ui/ErrorState'
import PageHeader from '../components/ui/PageHeader'
import Skeleton from '../components/ui/Skeleton'
import StatCard from '../components/ui/StatCard'
import useExpenseQuery from '../hooks/useExpenseQuery'
import { expenseErrorMessage, fetchDashboard } from '../services/expenses'
import { formatINR, formatNumber } from '../utils/format'
import { periodFromSearch } from '../utils/period'

const ExpenseCharts = lazy(() => import('../components/ExpenseCharts'))

function Allocations({ rows }) {
  return (
    <Card as="section" className="p-5">
      <h3 className="font-semibold">Remaining category allocations</h3>
      <p className="mt-1 text-sm text-muted">Available amounts for the selected period.</p>
      {rows.length ? (
        <ul className="mt-3 divide-y divide-line">
          {rows.map((row) => (
            <li key={row.category} className="flex items-center justify-between gap-3 py-2.5 text-sm">
              <div className="min-w-0">
                <p className="font-medium break-words">{row.category}</p>
                <p className="text-muted">{formatINR(row.used_amount)} of {formatINR(row.allocated_amount)} used</p>
              </div>
              <span className={`shrink-0 font-semibold tabular-nums ${Number(row.remaining_amount) < 0 ? 'text-red-700' : 'text-brand-strong'}`}>
                {formatINR(row.remaining_amount)}
              </span>
            </li>
          ))}
        </ul>
      ) : <EmptyState icon={Wallet} title="No category allocations" />}
    </Card>
  )
}

function DashboardContent({ data }) {
  const savings = data.savings_rate === null ? null : `${formatNumber(data.savings_rate)}%`
  return (
    <>
      <section aria-label="Financial summary" className="grid gap-2 min-[390px]:grid-cols-2 sm:grid-cols-3 xl:grid-cols-5">
        <StatCard label="Income" value={formatINR(data.income)} icon={ArrowDownToLine} />
        <StatCard label="Consumption expenses" value={formatINR(data.consumption_expenses)} icon={Wallet} />
        <StatCard label="Investments" value={formatINR(data.investment_contributions)} icon={Landmark} tone="accent" />
        <StatCard label="Unallocated cash" value={formatINR(data.unallocated_cash)} icon={PiggyBank} />
        <StatCard label="Savings rate" value={savings} icon={ChartNoAxesColumnIncreasing}
          description={savings === null ? 'No income recorded' : 'Share of income left after consumption'} />
      </section>
      <RecentInsights />
      <Suspense fallback={<div role="status"><span className="sr-only">Loading charts</span><Skeleton className="h-72" /></div>}>
        <ExpenseCharts dashboard={data} />
      </Suspense>
      <div className="grid items-start gap-5 2xl:grid-cols-[minmax(0,1fr)_minmax(0,1.65fr)]">
        <Allocations rows={data.remaining_allocations} />
        <TransactionTable
          title="Recent transactions" rows={data.recent_transactions}
          action={<WorkspaceLink to="/transactions" className={buttonStyles('secondary')}>View transactions</WorkspaceLink>}
        />
      </div>
    </>
  )
}

export default function OverviewPage() {
  const [params] = useSearchParams()
  const { data, error, isLoading, retry } = useExpenseQuery(fetchDashboard, periodFromSearch(params))
  return (
    <div className="space-y-5 lg:space-y-6">
      <PageHeader title="Your finances" description="Track income, spending and budgets in one place." actions={<PeriodPicker />} />
      {isLoading && (
        <div role="status" className="grid gap-3">
          <span className="sr-only">Loading dashboard</span>
          <Skeleton className="h-28" /><Skeleton className="h-72" />
        </div>
      )}
      {error && <ErrorState title="Could not load the dashboard" description={expenseErrorMessage(error)} onRetry={retry} />}
      {data && <DashboardContent data={data} />}
    </div>
  )
}
