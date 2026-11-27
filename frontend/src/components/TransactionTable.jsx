import { ChevronDown, ReceiptText } from 'lucide-react'
import { useCallback, useId, useState } from 'react'
import useApiRequest from '../hooks/useApiRequest'
import { expenseErrorMessage, fetchTransaction } from '../services/expenses'
import { formatDate, formatINR, formatNumber } from '../utils/format'
import Button from './ui/Button'
import Card from './ui/Card'
import DataTable from './ui/DataTable'
import EmptyState from './ui/EmptyState'
import ErrorState from './ui/ErrorState'
import Skeleton from './ui/Skeleton'

const typeLabels = { INCOME: 'Income', INVESTMENT_CONTRIBUTION: 'Investment', CONSUMPTION_EXPENSE: 'Expense' }

function ReceiptDetails({ transactionId, id }) {
  const request = useCallback((signal) => fetchTransaction(transactionId, signal), [transactionId])
  const { data, error, isLoading, retry } = useApiRequest(request)

  return (
    <div id={id} className="rounded-control border border-line bg-surface p-4">
      {isLoading && <div role="status"><span className="sr-only">Loading receipt</span><Skeleton className="w-2/3" /></div>}
      {error && <ErrorState title="Could not load receipt" description={expenseErrorMessage(error)} onRetry={retry} />}
      {data && (
        <>
          <p className="font-semibold">{data.receipt_items.length ? 'Itemised receipt' : 'Transaction details'}</p>
          <p className="mt-1 text-muted">
            {[data.is_essential ? 'Essential' : 'Discretionary', data.order_meal_slot].filter(Boolean).join(' · ')}
          </p>
          {data.notes && <p className="mt-2 break-words whitespace-pre-wrap text-muted">{data.notes}</p>}
          {data.receipt_items.length > 0 && (
            <ul className="mt-3 divide-y divide-line">
              {data.receipt_items.map((item) => (
                <li key={item.id} className="flex justify-between gap-2 py-2">
                  <div className="min-w-0 break-words">
                    <p className="font-medium">{item.item_name}</p>
                    <p className="text-muted">{formatNumber(item.quantity)} {item.unit} × {formatINR(item.unit_price)}</p>
                  </div>
                  <span className="shrink-0 font-medium tabular-nums">{formatINR(item.total_price)}</span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  )
}

export default function TransactionTable({
  title, rows, loading, action, emptyAction, emptyTitle = 'No transactions in this period', queryKey,
}) {
  const tableId = useId()
  const [expanded, setExpanded] = useState(null)
  const openId = !loading && expanded?.queryKey === queryKey ? expanded?.id : null
  const detailsId = (id) => `${tableId}-receipt-${id}`
  const columns = [
    { key: 'date', label: 'Date', className: 'hidden whitespace-nowrap sm:table-cell', render: (row) => formatDate(row.date) },
    {
      key: 'merchant', label: 'Merchant',
      render: (row) => (
        <div className="min-w-0">
          <p className="font-medium break-words [overflow-wrap:anywhere]">{row.merchant}</p>
          <p className="mt-0.5 text-xs text-muted sm:hidden">{formatDate(row.date)}</p>
          <p className="mt-0.5 text-xs break-words text-muted md:hidden">{row.category} · {row.platform || 'Direct'}</p>
        </div>
      ),
    },
    {
      key: 'category', label: 'Category', className: 'hidden md:table-cell',
      render: (row) => <span className="inline-block rounded-control bg-brand-soft px-2 py-1 text-xs break-words text-brand-strong">{row.category}</span>,
    },
    { key: 'platform', label: 'Platform', className: 'hidden md:table-cell break-words', render: (row) => row.platform || 'Direct' },
    {
      key: 'amount', label: 'Amount', className: 'text-right whitespace-nowrap',
      render: (row) => <>
        <p className={`font-semibold tabular-nums ${row.transaction_type === 'INCOME' ? 'text-brand-strong' : ''}`}>{formatINR(row.amount)}</p>
        <p className="text-xs text-muted">{typeLabels[row.transaction_type]}</p>
      </>,
    },
    {
      key: 'details', label: <span className="sr-only">Details</span>, className: 'w-14 px-1!',
      render: (row) => (
        <Button
          variant="ghost" size="icon" aria-expanded={openId === row.id}
          aria-controls={openId === row.id ? detailsId(row.id) : undefined}
          aria-label={`${openId === row.id ? 'Hide' : 'Show'} ${row.has_receipt ? 'receipt' : 'details'} for ${row.merchant}`}
          onClick={() => setExpanded(openId === row.id ? null : { id: row.id, queryKey })}
        >
          <ChevronDown aria-hidden="true" className={`size-4 ${openId === row.id ? 'rotate-180' : ''}`} />
        </Button>
      ),
    },
  ]

  return (
    <Card as="section">
      <div className="flex flex-wrap items-center justify-between gap-3 p-5">
        <h3 className="font-semibold">{title}</h3>
        {action}
      </div>
      <DataTable
        caption={title} columns={columns} rows={rows} getRowKey={(row) => row.id} loading={loading}
        emptyState={<EmptyState icon={ReceiptText} title={emptyTitle} action={emptyAction} />}
        renderDetails={(row) => openId === row.id && <ReceiptDetails id={detailsId(row.id)} transactionId={row.id} />}
      />
    </Card>
  )
}
