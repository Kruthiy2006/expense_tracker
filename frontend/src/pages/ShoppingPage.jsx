import { FlaskConical } from 'lucide-react'
import { useRef, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import { ApprovalModal, CartSummary, LatestApproval, PlatformComparison } from '../components/ShoppingReview'
import ShoppingProducts from '../components/ShoppingProducts'
import ErrorState from '../components/ui/ErrorState'
import PageHeader from '../components/ui/PageHeader'
import Skeleton from '../components/ui/Skeleton'
import Toast from '../components/ui/Toast'
import useExpenseQuery from '../hooks/useExpenseQuery'
import { expenseErrorMessage } from '../services/expenses'
import { approveCart, fetchSmartCart, generateDraft, saveCart } from '../services/shopping'

export default function ShoppingPage() {
  const { refreshExpenses } = useOutletContext()
  const { data, error, isLoading, retry } = useExpenseQuery(fetchSmartCart, {})
  const [updated, setUpdated] = useState(null)
  const [notice, setNotice] = useState(null)
  const [errorMessage, setErrorMessage] = useState(null)
  const [busy, setBusy] = useState(false)
  const [review, setReview] = useState(false)
  const writing = useRef(false)
  const current = updated ?? data
  const cart = current?.cart
  const quote = cart?.platforms.find((row) => row.platform === cart.selected_platform)

  async function mutate(request, success, onError) {
    if (writing.current) return
    writing.current = true
    setBusy(true)
    setErrorMessage(null)
    try {
      success(await request())
    } catch (requestError) {
      setErrorMessage(expenseErrorMessage(requestError))
      onError?.(requestError)
    } finally {
      writing.current = false
      setBusy(false)
    }
  }

  function edit(platform, sku, changes) {
    const items = cart.items.map(({ sku_code, quantity, is_included, preferred_sku_code }) => ({
      sku_code, quantity, is_included, preferred_sku_code, ...(sku_code === sku ? changes : {}),
    }))
    mutate(() => saveCart(cart.id, { selected_platform: platform, items }), setUpdated)
  }

  function confirm() {
    mutate(() => approveCart(cart), () => {
      setReview(false)
      setUpdated(null)
      setNotice('Simulated order approved. A demo expense was added to Transactions.')
      refreshExpenses()
    }, (requestError) => {
      setReview(false)
      if (requestError.status === 409) {
        setUpdated(null)
        retry()
      }
    })
  }

  return (
    <div className="space-y-5 lg:space-y-6">
      <PageHeader
        title="Your grocery cart"
        description="Review estimated purchases, compare platforms, and approve a simulated order."
        actions={<span className="inline-flex items-center gap-2 rounded-control border border-indigo-100 bg-accent-soft px-3 py-2 text-sm font-medium text-accent">
          <FlaskConical aria-hidden="true" className="size-4" /> Simulated catalogue
        </span>}
      />
      {notice && <Toast tone="success" message={notice} onDismiss={() => setNotice(null)} />}
      {errorMessage && <ErrorState title="Cart update failed" description={errorMessage} />}
      {busy && <p className="sr-only" role="status">{review ? 'Recording simulated order' : 'Updating cart quote'}</p>}
      {isLoading && !current && (
        <div role="status" className="grid gap-3">
          <span className="sr-only">Loading suggested cart</span><Skeleton className="h-28" /><Skeleton className="h-72" />
        </div>
      )}
      {error && !current && <ErrorState title="Could not load Smart Shopping" description={expenseErrorMessage(error)} onRetry={retry} />}
      {cart && (
        <>
          {current.latest_approval && <LatestApproval approval={current.latest_approval} />}
          <PlatformComparison cart={cart} busy={busy} onSelect={(platform) => {
            if (platform !== cart.selected_platform) edit(platform)
          }} />
          <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.65fr)_minmax(18rem,1fr)]">
            <ShoppingProducts cart={cart} quote={quote} busy={busy}
              changeItem={(sku, changes) => edit(cart.selected_platform, sku, changes)} />
            <CartSummary cart={cart} quote={quote} budget={current.grocery_budget} busy={busy}
              onDraft={() => mutate(generateDraft, setUpdated)} onReview={() => setReview(true)} />
          </div>
          <ApprovalModal quote={quote} open={review} busy={busy} onClose={() => setReview(false)} onApprove={confirm} />
        </>
      )}
    </div>
  )
}
