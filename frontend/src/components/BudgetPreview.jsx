import { formatINR, formatMonth } from '../utils/format'
import Button from './ui/Button'
import DataTable from './ui/DataTable'
import ErrorState from './ui/ErrorState'
import Modal from './ui/Modal'
import Skeleton from './ui/Skeleton'

const columns = [
  { key: 'category', label: 'Category', className: 'px-2! sm:px-4!',
    render: (row) => <span className="font-medium [overflow-wrap:anywhere]">{row.category}</span> },
  { key: 'current_amount', label: 'Current', className: 'px-2! text-right whitespace-nowrap sm:px-4!',
    render: (row) => formatINR(row.current_amount) },
  { key: 'median_spending', label: 'Median spend', className: 'hidden text-right whitespace-nowrap sm:table-cell',
    render: (row) => formatINR(row.median_spending) },
  { key: 'recommended_amount', label: 'Proposed', className: 'px-2! text-right whitespace-nowrap sm:px-4!',
    render: (row) => <span className="font-semibold">{formatINR(row.recommended_amount)}</span> },
]

export default function BudgetPreview({ open, busy, loading, result, error, onClose, onApply }) {
  return (
    <Modal id="calibration-preview" wide open={open} title="Review recommended allocations" onClose={() => { if (!busy) onClose() }}>
      <div className="space-y-4">
        {loading && <div role="status" className="space-y-2"><p>Calculating recommendations…</p><Skeleton className="h-24" /></div>}
        {error && <ErrorState title="Could not complete calibration" description={error} />}
        {result && (
          <>
            <p className="text-sm text-muted">
              {result.history_count} completed {result.history_count === 1 ? 'month' : 'months'} used
              {result.months_used.length > 0 && ` · ${result.months_used.map(formatMonth).join(', ')}`}
            </p>
            {result.warnings.map((warning) => (
              <p key={warning} role="status" className="rounded-control border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">{warning}</p>
            ))}
            <div className="grid grid-cols-2 gap-3 rounded-control bg-canvas p-3 text-sm">
              <div><p className="text-muted">Monthly income</p><p className="font-semibold">{formatINR(result.monthly_income)}</p></div>
              <div><p className="text-muted">Estimated essential obligations</p><p className="font-semibold">{formatINR(result.essential_obligations)}</p></div>
            </div>
            <DataTable caption="Current and proposed allocations" columns={columns} rows={result.allocations} getRowKey={(row) => row.category} />
            {result.status === 'ready' && (
              <dl className="grid gap-3 rounded-control bg-canvas p-3 text-sm sm:grid-cols-3">
                <div><dt className="text-muted">Current total</dt><dd className="font-semibold">{formatINR(result.current_total)}</dd></div>
                <div><dt className="text-muted">Proposed total</dt><dd className="font-semibold">{formatINR(result.recommended_total)}</dd></div>
                <div><dt className="text-muted">Proposed unallocated</dt><dd className="font-semibold">{formatINR(result.unallocated_amount)}</dd></div>
              </dl>
            )}
          </>
        )}
        <div className="flex flex-wrap justify-end gap-2 border-t border-line pt-3">
          <Button variant="secondary" disabled={busy} onClick={onClose}>Close</Button>
          <Button disabled={busy || !result?.preview_token} onClick={onApply}>
            {busy ? 'Applying…' : 'Apply recommendations'}
          </Button>
        </div>
      </div>
    </Modal>
  )
}
