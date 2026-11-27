import { BadgeIndianRupee, CalendarDays, CircleAlert, SlidersHorizontal, Wallet } from 'lucide-react'
import { useCallback, useRef, useState } from 'react'
import useApiRequest from '../hooks/useApiRequest'
import { previewCalibration, putBudget } from '../services/budget'
import { expenseErrorMessage } from '../services/expenses'
import { formatDate, formatINR } from '../utils/format'
import { moneyInPaise } from '../utils/receipt'
import BudgetCategoryCard, { BudgetProgress } from './BudgetCategoryCard'
import BudgetPreview from './BudgetPreview'
import Button from './ui/Button'
import Card from './ui/Card'
import ErrorState from './ui/ErrorState'
import Input from './ui/Input'
import StatCard from './ui/StatCard'

function initialFields(budget) {
  return {
    amounts: Object.fromEntries(budget.categories.map((row) => [row.category, row.allocated_amount])),
    cap: budget.weekly_food_delivery.cap_amount ?? '',
  }
}

function WeeklyCap({ week, value, invalid, disabled, onChange }) {
  return (
    <Card as="section" className="grid items-start gap-4 p-4 sm:p-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <div>
        <h3 className="flex items-center gap-2 font-semibold"><CalendarDays aria-hidden="true" className="size-[1.125rem] text-accent" /> Weekly food delivery cap</h3>
        <p className="mt-1 text-sm text-muted">{formatDate(week.start_date)} – {formatDate(week.end_date)} · Bengaluru time</p>
        <p className="mt-3 text-sm font-medium">Spent {formatINR(week.spent_amount)} on Swiggy and Zomato this week</p>
        {week.cap_amount !== null && (
          <p className={`mt-1 text-sm ${week.is_exceeded ? 'font-semibold text-red-800' : 'text-muted'}`}>
            {formatINR(week.remaining_amount)} remaining · {week.is_exceeded ? 'Cap exceeded' : 'Within cap'}
          </p>
        )}
      </div>
      <div className="space-y-4">
        <Input label="Weekly cap (INR)" value={value}
          inputMode="decimal" maxLength={15} disabled={disabled}
          error={invalid ? 'Enter a valid amount.' : undefined} hint="Leave blank to turn off the cap."
          onChange={(event) => onChange(event.target.value)} />
        {week.cap_amount !== null && (
          <BudgetProgress allocated={week.cap_amount} spent={week.spent_amount}
            percent={week.utilisation_percent} overspent={week.is_exceeded} />
        )}
      </div>
    </Card>
  )
}

export default function BudgetPlanner({ budget, onSave, reload }) {
  const [fields, setFields] = useState(() => initialFields(budget))
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const [modalError, setModalError] = useState(null)
  const [showPreview, setShowPreview] = useState(false)
  const [recommendation, setRecommendation] = useState(null)
  const writing = useRef(false)
  const changed = budget.categories
    .filter((row) => fields.amounts[row.category] !== row.allocated_amount)
    .map((row) => ({ category: row.category, allocated_amount: fields.amounts[row.category] }))
  const changedCap = fields.cap !== (budget.weekly_food_delivery.cap_amount ?? '')
  const dirty = changed.length > 0 || changedCap
  const invalidCap = fields.cap !== '' && moneyInPaise(fields.cap) === null
  const invalidInput = invalidCap || changed.some((row) => moneyInPaise(row.allocated_amount) === null)
  const payload = dirty && !invalidInput ? JSON.stringify({
    allocations: changed, revision: budget.revision,
    ...(changedCap && { weekly_food_delivery_cap: fields.cap || null }),
  }) : null
  const validate = useCallback((signal) => payload
    ? putBudget(budget.month, { ...JSON.parse(payload), mode: 'validate' }, signal)
    : Promise.resolve(null), [budget.month, payload])
  const validation = useApiRequest(validate)
  const view = validation.data ?? budget

  async function perform(type, request, done, failed) {
    if (writing.current) return
    writing.current = true
    setBusy(type)
    try {
      done(await request())
    } catch (requestError) {
      failed(requestError)
    } finally {
      setBusy(null)
      writing.current = false
    }
  }

  function save(event) {
    event.preventDefault()
    if (!payload || !validation.data || view.is_overallocated || busy) return
    setError(null)
    perform('saving', () => putBudget(budget.month, { ...JSON.parse(payload), mode: 'manual' }),
      (result) => onSave(result, 'Budget saved.'), setError)
  }

  function openPreview() {
    setRecommendation(null)
    setModalError(null)
    setShowPreview(true)
    perform('previewing', previewCalibration, setRecommendation, setModalError)
  }

  function applyRecommendation() {
    if (!recommendation?.preview_token) return
    setModalError(null)
    const payload = { mode: 'apply_recommendation', preview_token: recommendation.preview_token, confirm: true }
    perform('applying', () => putBudget(budget.month, payload), (result) => {
      setShowPreview(false)
      onSave(result, 'Recommended allocations applied.')
    }, (requestError) => {
      if (requestError.status === 409) setRecommendation(null)
      setModalError(requestError)
    })
  }

  return (
    <>
      <form onSubmit={save} className="space-y-5 lg:space-y-6">
        <section aria-label="Allocation overview" className="grid gap-3 sm:grid-cols-3">
          <StatCard label="Monthly income" value={formatINR(view.monthly_income)} icon={BadgeIndianRupee} />
          <StatCard label="Total allocated" value={formatINR(view.total_allocated)} icon={Wallet} tone="accent" />
          <StatCard label="Unallocated income" value={formatINR(view.unallocated_amount)} icon={SlidersHorizontal} />
        </section>
        <Card className="space-y-3 p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="font-semibold">{dirty ? 'Unsaved budget edits' : 'Monthly allocation plan'}</p>
              <p className="mt-1 text-sm text-muted">
                {dirty ? 'Save or reset edits to preview a calibration.' : 'Allocations carry across months. This view shows spending for the selected month.'}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {dirty && <Button variant="ghost" disabled={Boolean(busy)}
                onClick={() => { setFields(initialFields(budget)); setError(null) }}>Reset edits</Button>}
              <Button variant="secondary" aria-haspopup="dialog" aria-controls="calibration-preview"
                disabled={dirty || Boolean(busy)} onClick={openPreview}>Auto-Calibrate to My Lifestyle</Button>
              <Button type="submit" disabled={!dirty || invalidInput || !validation.data || view.is_overallocated || Boolean(busy)}>
                {busy === 'saving' ? 'Saving…' : 'Save budget'}
              </Button>
            </div>
          </div>
          {dirty && payload && validation.isLoading && <p role="status" className="text-sm text-muted">Checking allocations…</p>}
          {view.is_overallocated && (
            <p role="alert" className="flex items-start gap-2 rounded-control bg-red-50 p-3 text-sm font-medium text-red-800">
              <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              Allocated more than monthly income. Reduce allocations until unallocated income is zero or higher.
            </p>
          )}
          {(error || validation.error) && <ErrorState title="Budget could not be saved"
            description={expenseErrorMessage(error || validation.error)}
            onRetry={(error || validation.error).status === 409 ? reload : undefined} retryLabel="Reload budget" />}
        </Card>
        <div className="grid gap-4 xl:grid-cols-2">
          {view.categories.map((row) => (
            <BudgetCategoryCard key={row.category} category={row} income={budget.monthly_income} value={fields.amounts[row.category]}
              invalid={moneyInPaise(fields.amounts[row.category]) === null} disabled={Boolean(busy)}
              onChange={(value) => setFields((previous) => ({
                ...previous, amounts: { ...previous.amounts, [row.category]: value },
              }))} />
          ))}
        </div>
        <WeeklyCap week={view.weekly_food_delivery} value={fields.cap} invalid={invalidCap} disabled={Boolean(busy)}
          onChange={(cap) => setFields((previous) => ({ ...previous, cap }))} />
      </form>
      <BudgetPreview open={showPreview} busy={busy === 'applying'} loading={busy === 'previewing'}
        result={recommendation} error={modalError && expenseErrorMessage(modalError)}
        onClose={() => setShowPreview(false)} onApply={applyRecommendation} />
    </>
  )
}
