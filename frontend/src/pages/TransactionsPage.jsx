import { ChevronLeft, ChevronRight, Plus, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useOutletContext, useSearchParams } from 'react-router-dom'
import ExpenseModal from '../components/ExpenseModal'
import PeriodPicker from '../components/PeriodPicker'
import TransactionTable from '../components/TransactionTable'
import Button from '../components/ui/Button'
import Card from '../components/ui/Card'
import ErrorState from '../components/ui/ErrorState'
import Input from '../components/ui/Input'
import PageHeader from '../components/ui/PageHeader'
import Select from '../components/ui/Select'
import Toast from '../components/ui/Toast'
import useExpenseQuery from '../hooks/useExpenseQuery'
import { expenseErrorMessage, fetchTransactions } from '../services/expenses'
import { formatNumber } from '../utils/format'
import { periodFromSearch } from '../utils/period'

function FilterSelect({ label, options, value, onChange }) {
  const choices = value && !options.includes(value) ? [value, ...options] : options
  return (
    <Select label={label} value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">All {label.toLowerCase() === 'category' ? 'categories' : 'platforms'}</option>
      {choices.map((choice) => <option key={choice}>{choice}</option>)}
    </Select>
  )
}

function Pagination({ total, page, pageSize, onPage }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  if (pages === 1 && page === 1) return null
  const from = (page - 1) * pageSize + 1
  return (
    <nav aria-label="Transactions pagination" className="flex flex-wrap items-center justify-between gap-3">
      <p className="text-sm text-muted">
        {from <= total ? `${formatNumber(from)}–${formatNumber(Math.min(total, from + pageSize - 1))} of ${formatNumber(total)}` : 'No transactions on this page'}
      </p>
      <div className="flex items-center gap-2">
        <Button variant="secondary" size="icon" aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          <ChevronLeft aria-hidden="true" className="size-4" />
        </Button>
        <span className="px-1 text-sm text-muted">Page {formatNumber(page)} of {formatNumber(pages)}</span>
        <Button variant="secondary" size="icon" aria-label="Next page" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          <ChevronRight aria-hidden="true" className="size-4" />
        </Button>
      </div>
    </nav>
  )
}

export default function TransactionsPage() {
  const [params, setParams] = useSearchParams()
  const { refreshExpenses } = useOutletContext()
  const [showExpense, setShowExpense] = useState(false)
  const [notification, setNotification] = useState(null)
  const search = params.get('search') ?? ''
  const [draft, setDraft] = useState(search)
  const category = params.get('category') ?? ''
  const platform = params.get('platform') ?? ''
  const requestedPage = Number(params.get('page'))
  const page = Number.isInteger(requestedPage) && requestedPage > 0 && requestedPage <= 1_000_000 ? requestedPage : 1
  const filters = {
    ...periodFromSearch(params), page,
    ...(search && { search }), ...(category && { category }), ...(platform && { platform }),
  }
  const { data, error, isLoading, retry } = useExpenseQuery(fetchTransactions, filters)
  const filtered = Boolean(search || category || platform)

  useEffect(() => setDraft(search), [search])

  function updateFilters(updates) {
    setParams((current) => {
      const next = new URLSearchParams(current)
      if (!Object.hasOwn(updates, 'page')) next.delete('page')
      for (const [key, value] of Object.entries(updates)) {
        if (value) next.set(key, value)
        else next.delete(key)
      }
      return next
    })
  }

  function clearFilters() {
    setDraft('')
    updateFilters({ search: '', category: '', platform: '' })
  }

  function saved(transaction) {
    setShowExpense(false)
    setNotification('Expense saved.')
    setParams({ month: transaction.date.slice(0, 7) }, { replace: true })
    refreshExpenses()
  }

  return (
    <div className="space-y-5 lg:space-y-6">
      <PageHeader title="Transaction history" description="Review purchases, income and investment contributions." actions={
        <Button aria-haspopup="dialog" aria-controls="add-expense" onClick={() => setShowExpense(true)}>
          <Plus aria-hidden="true" className="size-4" /> Add expense / receipt
        </Button>
      } />
      {notification && <Toast tone="success" message={notification} onDismiss={() => setNotification(null)} />}
      <Card className="grid gap-4 p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-2"><PeriodPicker /></div>
        <form className="grid gap-3 sm:grid-cols-2 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)] xl:items-end"
          onSubmit={(event) => { event.preventDefault(); updateFilters({ search: draft.trim() }) }}>
          <div className="grid grid-cols-[minmax(0,1fr)_auto] items-end gap-2 sm:col-span-2 xl:col-span-1">
            <Input label="Search transactions" type="search" value={draft} maxLength={160} placeholder="Merchant, category or notes"
              onChange={(event) => setDraft(event.target.value)} />
            <Button variant="secondary" type="submit"><Search aria-hidden="true" className="size-4" /> Search</Button>
          </div>
          <FilterSelect label="Category" options={data?.categories ?? []} value={category}
            onChange={(value) => updateFilters({ category: value })} />
          <FilterSelect label="Platform" options={data?.platforms ?? []} value={platform}
            onChange={(value) => updateFilters({ platform: value })} />
        </form>
      </Card>
      {error ? (
        <ErrorState title="Could not load transactions" description={expenseErrorMessage(error)} onRetry={retry} />
      ) : (
        <TransactionTable
          title="Activity" rows={data?.items ?? []} loading={isLoading} queryKey={JSON.stringify(filters)}
          emptyTitle={filtered ? 'No transactions match your filters' : 'No transactions in this period'}
          action={filtered && <Button variant="ghost" onClick={clearFilters}>Clear filters</Button>}
        />
      )}
      {data && <Pagination total={data.total} page={data.page} pageSize={data.page_size} onPage={(value) => updateFilters({ page: value })} />}
      <ExpenseModal open={showExpense} onClose={() => setShowExpense(false)} onSaved={saved}
        categories={data?.categories ?? []} platforms={data?.platforms ?? []} receiptSkus={data?.receipt_skus ?? []} />
    </div>
  )
}
