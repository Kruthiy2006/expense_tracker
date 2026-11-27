import { Check, CircleCheck, ReceiptText } from 'lucide-react'
import { Link } from 'react-router-dom'
import { formatINR, formatNumber } from '../utils/format'
import Button, { buttonStyles } from './ui/Button'
import Card from './ui/Card'
import Modal from './ui/Modal'

export function PlatformComparison({ cart, busy, onSelect }) {
  if (!cart.items.length) return null
  return (
    <section aria-labelledby="platform-compare">
      <div className="mb-3">
        <h3 id="platform-compare" className="font-semibold">Compare platforms</h3>
        <p className="mt-1 text-sm text-muted">Simulated totals include one delivery fee for each complete basket.</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        {cart.platforms.map((quote) => {
          const selected = quote.platform === cart.selected_platform
          const canSelect = Boolean(cart.id)
          return (
            <Card key={quote.platform} as={canSelect ? 'button' : 'div'}
              {...(canSelect && {
                type: 'button', disabled: busy, 'aria-pressed': selected, onClick: () => onSelect(quote.platform),
              })}
              className={`p-4 text-left ${selected ? 'border-brand-strong! bg-brand-soft!' : canSelect ? 'hover:bg-slate-50' : ''}`}>
              <span className="flex justify-between gap-2 text-sm font-semibold">
                {quote.platform}
                {selected && <Check aria-hidden="true" className="size-4 text-brand-strong" />}
              </span>
              <span className="mt-2 block text-lg font-semibold tracking-tight tabular-nums">
                {quote.total === null ? 'Unavailable' : formatINR(quote.total)}
              </span>
              <span className="mt-1 block text-xs text-muted">
                {quote.total !== null
                  ? `${formatINR(quote.delivery_fee)} delivery included`
                  : quote.unavailable_skus.length
                    ? `${formatNumber(quote.unavailable_skus.length)} ${quote.unavailable_skus.length === 1 ? 'item' : 'items'} unavailable`
                    : 'Include an item to price this basket'}
              </span>
            </Card>
          )
        })}
      </div>
    </section>
  )
}

function PriceBreakdown({ quote }) {
  return (
    <dl className="space-y-2 text-sm">
      <div className="flex justify-between gap-3"><dt className="text-muted">Items</dt><dd>{formatINR(quote.merchandise_total)}</dd></div>
      <div className="flex justify-between gap-3"><dt className="text-muted">Delivery</dt><dd>{formatINR(quote.delivery_fee)}</dd></div>
      <div className="flex justify-between gap-3 border-t border-line pt-2 font-semibold">
        <dt>Simulated total</dt><dd>{formatINR(quote.total)}</dd>
      </div>
    </dl>
  )
}

export function CartSummary({ cart, quote, budget, busy, onDraft, onReview }) {
  const complete = quote?.total != null
  return (
    <Card as="section" className="space-y-4 p-5">
      <div>
        <h3 className="font-semibold">Price summary</h3>
        <p className="mt-1 text-sm text-muted">{quote?.platform ?? 'Choose a platform for your basket.'}</p>
      </div>
      {complete ? (
        <>
          <PriceBreakdown quote={quote} />
          <div className="rounded-control bg-brand-soft p-3 text-sm">
            <p className="font-semibold text-brand-strong">Potential savings {formatINR(cart.potential_savings)}</p>
            <p className="mt-1 text-muted">Compared with {formatINR(cart.baseline_total)}, the highest complete quote for the same requested basket.</p>
          </div>
        </>
      ) : <p className="text-sm text-muted">A complete quote needs at least one included item and stock for every included item.</p>}
      {budget && (
        <div className="flex justify-between gap-3 border-t border-line pt-3 text-sm">
          <span className="text-muted">Grocery budget remaining this month</span>
          <span className="shrink-0 font-semibold">{formatINR(budget.remaining_amount)}</span>
        </div>
      )}
      {cart.id ? (
        <Button className="w-full" disabled={!cart.quote_token || busy} aria-haspopup="dialog" onClick={onReview}>
          Review demo order
        </Button>
      ) : (
        <Button className="w-full" disabled={!cart.items.length || busy} onClick={onDraft}>Start draft</Button>
      )}
    </Card>
  )
}

export function ApprovalModal({ quote, open, onClose, onApprove, busy }) {
  return (
    <Modal title="Review simulated order" open={open} onClose={() => { if (!busy) onClose() }}>
      {quote?.total != null && (
        <div className="space-y-4">
          <p className="text-sm text-muted">Approval records a simulated {quote.platform} expense in FinPulse AI.</p>
          <ul tabIndex={0} aria-label="Items in the demo order" className="max-h-48 divide-y divide-line overflow-y-auto rounded-control border border-line">
            {quote.items.map((item) => (
              <li key={item.anchor_sku_code} className="flex justify-between gap-3 p-2.5 text-sm">
                <span>{item.package_count} × {item.item_name}</span>
                <span className="shrink-0 font-medium">{formatINR(item.subtotal)}</span>
              </li>
            ))}
          </ul>
          <PriceBreakdown quote={quote} />
          <div className="flex flex-wrap justify-end gap-2 border-t border-line pt-3">
            <Button variant="secondary" disabled={busy} onClick={onClose}>Cancel</Button>
            <Button disabled={busy} onClick={onApprove}>
              {busy ? 'Approving…' : 'Approve & Place Demo Order'}
            </Button>
          </div>
        </div>
      )}
    </Modal>
  )
}

export function LatestApproval({ approval }) {
  const search = new URLSearchParams({
    month: approval.transaction_date.slice(0, 7), search: `demo cart #${approval.cart_id} (simulated)`,
  })
  return (
    <Card as="section" className="flex flex-wrap items-center justify-between gap-3 p-4 sm:p-5">
      <div className="flex items-start gap-3">
        <CircleCheck aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-brand-strong" />
        <div>
          <h3 className="font-semibold">Latest simulated order</h3>
          <p className="mt-1 text-sm text-muted">{approval.quote.platform} · {formatINR(approval.quote.total)} · Approved</p>
        </div>
      </div>
      <Link to={`/transactions?${search}`} className={buttonStyles('secondary')}>
        <ReceiptText aria-hidden="true" className="size-4" /> View demo expense
      </Link>
    </Card>
  )
}
