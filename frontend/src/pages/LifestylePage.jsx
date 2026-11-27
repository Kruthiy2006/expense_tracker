import { CreditCard, ReceiptText, ShoppingBag } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { useSearchParams } from 'react-router-dom'
import CadenceTable from '../components/CadenceTable'
import LifestylePatterns from '../components/LifestylePatterns'
import PeriodPicker from '../components/PeriodPicker'
import ErrorState from '../components/ui/ErrorState'
import PageHeader from '../components/ui/PageHeader'
import Skeleton from '../components/ui/Skeleton'
import StatCard from '../components/ui/StatCard'
import useExpenseQuery from '../hooks/useExpenseQuery'
import { expenseErrorMessage, fetchLifestyle } from '../services/expenses'
import { formatINR, formatNumber } from '../utils/format'
import { periodFromSearch } from '../utils/period'

const LifestyleCharts = lazy(() => import('../components/LifestyleCharts'))

export default function LifestylePage() {
  const [params] = useSearchParams()
  const { data, error, isLoading, retry } = useExpenseQuery(fetchLifestyle, periodFromSearch(params))
  return (
    <div className="space-y-5 lg:space-y-6">
      <PageHeader title="Spending habits" description="Explore delivery trends, meal spending and estimated repurchase dates."
        actions={<PeriodPicker />} />
      {isLoading && (
        <div role="status" className="grid gap-3">
          <span className="sr-only">Loading lifestyle data</span>
          <Skeleton className="h-28" /><Skeleton className="h-72" />
        </div>
      )}
      {error && <ErrorState title="Could not load lifestyle data" description={expenseErrorMessage(error)} onRetry={retry} />}
      {data && (
        <>
          <section aria-label="Delivery summary" className="grid gap-2 sm:grid-cols-3">
            <StatCard label="Delivery orders" value={formatNumber(data.delivery.total.count)} icon={ShoppingBag} />
            <StatCard label="Delivery spending" value={formatINR(data.delivery.total.spending)} icon={CreditCard} />
            <StatCard label="Average delivery order"
              value={data.delivery.total.average_order_value === null ? null : formatINR(data.delivery.total.average_order_value)}
              icon={ReceiptText} tone="accent" />
          </section>
          <Suspense fallback={<div role="status"><span className="sr-only">Loading charts</span><Skeleton className="h-72" /></div>}>
            <LifestyleCharts delivery={data.delivery} mealSlots={data.meal_slots} />
          </Suspense>
          <LifestylePatterns weekdays={data.weekdays} expenseSplit={data.expense_split} />
          <CadenceTable rows={data.cadence_profiles} asOf={data.as_of} />
        </>
      )}
    </div>
  )
}
