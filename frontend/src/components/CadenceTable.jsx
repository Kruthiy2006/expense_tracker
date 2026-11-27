import { Repeat2 } from 'lucide-react'
import { formatDate, formatNumber } from '../utils/format'
import Card from './ui/Card'
import DataTable from './ui/DataTable'
import EmptyState from './ui/EmptyState'
import ProgressBar from './ui/ProgressBar'

const statusStyle = {
  overdue: 'bg-red-50 text-red-800',
  due: 'bg-amber-50 text-amber-900',
  upcoming: 'bg-accent-soft text-accent',
}

function Status({ row }) {
  const days = Math.abs(row.days_until_due)
  const duration = `${formatNumber(days)} ${days === 1 ? 'day' : 'days'}`
  const labels = { overdue: 'Overdue', due: 'Due today', upcoming: 'Upcoming' }
  return (
    <>
      <span className={`inline-block rounded-control px-2 py-1 text-xs font-semibold ${statusStyle[row.status]}`}>
        {labels[row.status]}
      </span>
      {days > 0 && <p className="mt-1 text-xs text-muted">{row.status === 'overdue' ? `${duration} late` : `In ${duration}`}</p>}
    </>
  )
}

function PredictionProgress({ row }) {
  return <ProgressBar label="Elapsed" value={row.progress_percent} valueLabel={`${row.progress_percent}%`} />
}

function Confidence({ row }) {
  const percent = Math.round(Number(row.confidence_score) * 100)
  return <ProgressBar label="Confidence" value={percent} valueLabel={`${percent}%`} />
}

const columns = [
  {
    key: 'sku_code', label: 'Item',
    render: (row) => (
      <div>
        <p className="font-medium break-words [overflow-wrap:anywhere]">{row.item_name}</p>
        <p className="mt-0.5 text-xs break-words text-muted [overflow-wrap:anywhere]">{row.sku_code}</p>
        <div className="mt-2 space-y-1.5 text-xs text-muted xl:hidden">
          <p>Last bought {formatDate(row.last_purchased_date)}</p>
          <p>Median interval {formatNumber(row.median_interval_days)} days</p>
          <p>Estimated {formatDate(row.next_predicted_due_date)}</p>
          <div className="space-y-2 pt-1 sm:hidden">
            <PredictionProgress row={row} /><Confidence row={row} />
          </div>
        </div>
      </div>
    ),
  },
  { key: 'last_purchased_date', label: 'Last purchased', className: 'hidden whitespace-nowrap xl:table-cell',
    render: (row) => formatDate(row.last_purchased_date) },
  { key: 'median_interval_days', label: 'Median interval', className: 'hidden whitespace-nowrap xl:table-cell',
    render: (row) => `${formatNumber(row.median_interval_days)} days` },
  { key: 'next_predicted_due_date', label: 'Estimated repurchase', className: 'hidden whitespace-nowrap xl:table-cell',
    render: (row) => formatDate(row.next_predicted_due_date) },
  { key: 'progress_percent', label: 'Prediction progress', className: 'hidden min-w-32 sm:table-cell',
    render: (row) => <PredictionProgress row={row} /> },
  { key: 'confidence_score', label: 'Confidence', className: 'hidden min-w-32 sm:table-cell',
    render: (row) => <Confidence row={row} /> },
  { key: 'status', label: 'Status', className: 'w-24 align-top sm:w-auto sm:align-middle',
    render: (row) => <Status row={row} /> },
]

export default function CadenceTable({ rows, asOf }) {
  return (
    <Card as="section">
      <div className="flex flex-wrap items-start justify-between gap-3 px-5 py-4">
        <div>
          <h3 className="font-semibold">Recurring purchases</h3>
          <p className="mt-1 text-sm text-muted">Estimated repurchase dates use your full history of linked receipts.</p>
        </div>
        <p className="text-sm text-muted">As of {formatDate(asOf)}</p>
      </div>
      <DataTable caption="Recurring SKU purchase cadence" columns={columns} rows={rows} getRowKey={(row) => row.sku_code}
        emptyState={<EmptyState icon={Repeat2} title="No recurring purchases yet"
          description="A SKU needs purchases on three different dates before a repurchase estimate is available." />} />
    </Card>
  )
}
