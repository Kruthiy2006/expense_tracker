import { Plus, Trash2 } from 'lucide-react'
import { useId, useRef, useState } from 'react'
import { addExpense, expenseErrorMessage } from '../services/expenses'
import { formatINR, todayInBengaluru } from '../utils/format'
import { moneyFromPaise, moneyInPaise, receiptLineTotal } from '../utils/receipt'
import Button from './ui/Button'
import Input from './ui/Input'
import Modal from './ui/Modal'
import Select from './ui/Select'

const mealSlots = ['Breakfast', 'Lunch', 'Snack', 'Dinner']
const blankLine = { item_name: '', sku_code: '', quantity: '1', unit: 'item', unit_price: '' }

function ExpenseForm({ categories, platforms, receiptSkus, pending, setPending, onClose, onSaved }) {
  const [fields, setFields] = useState(() => ({
    merchant: '', platform: '', date: todayInBengaluru(), category: '', amount: '',
    is_essential: 'false', order_meal_slot: '', notes: '', delivery_fee: '',
  }))
  const [items, setItems] = useState([])
  const [error, setError] = useState('')
  const formError = useRef(null)
  const nextId = useRef(1)
  const submitting = useRef(false)
  const categoryList = useId()
  const platformList = useId()
  const totalLines = items.map((item) => receiptLineTotal(item.quantity, item.unit_price))
  const fee = !items.length || fields.delivery_fee === '' ? 0n : moneyInPaise(fields.delivery_fee)
  const receiptTotal = totalLines.includes(null) || fee === null
    ? null
    : totalLines.reduce((sum, value) => sum + value, fee)

  function binding(name) {
    return { value: fields[name], onChange: (event) => setFields({ ...fields, [name]: event.target.value }) }
  }

  function lineBinding(item, key) {
    return {
      value: item[key],
      onChange: (event) => setItems(items.map((row) => row.id === item.id ? { ...row, [key]: event.target.value } : row)),
    }
  }

  function showError(message) {
    setError(message)
    requestAnimationFrame(() => formError.current?.focus())
  }

  async function submit(event) {
    event.preventDefault()
    if (submitting.current) return
    setError('')
    const amount = moneyInPaise(fields.amount)
    const merchant = fields.merchant.trim()
    const category = fields.category.trim()
    if (!merchant || !category || !fields.date || fields.date > todayInBengaluru() || amount === null) {
      showError('Enter a merchant, category, valid date and amount with up to two decimal places.')
      return
    }
    if (items.some((item) => !item.item_name.trim() || !item.unit.trim()) || receiptTotal === null) {
      showError('Enter a name, unit, positive quantity and valid price for each receipt line.')
      return
    }
    if (items.length && receiptTotal !== amount) {
      showError(`The receipt adds up to ${formatINR(moneyFromPaise(receiptTotal))}. Match the expense amount to the receipt total.`)
      return
    }
    const receiptItems = items.map(({ item_name, sku_code, quantity, unit, unit_price }) => ({
      item_name: item_name.trim(), sku_code: sku_code || null, quantity, unit: unit.trim(), unit_price,
    }))
    if (items.length && fee > 0n) receiptItems.push({
      item_name: 'Delivery fee', category: 'Delivery Fee', quantity: '1', unit: 'fee', unit_price: moneyFromPaise(fee),
    })
    if (receiptItems.length > 50) {
      showError('Use at most 50 receipt lines, including any delivery fee.')
      return
    }
    submitting.current = true
    setPending(true)
    try {
      const saved = await addExpense({
        merchant, category, date: fields.date, platform: fields.platform.trim() || null, amount: fields.amount,
        is_essential: fields.is_essential === 'true', order_meal_slot: fields.order_meal_slot || null,
        notes: fields.notes.trim() || null, receipt_items: receiptItems,
      })
      onSaved(saved)
    } catch (requestError) {
      showError(expenseErrorMessage(requestError))
    } finally {
      submitting.current = false
      setPending(false)
    }
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2">
        <Input label="Merchant" required maxLength={160} {...binding('merchant')} />
        <Input label="Platform" list={platformList} maxLength={80} placeholder="Optional" {...binding('platform')} />
        <datalist id={platformList}>{platforms.map((name) => <option key={name} value={name} />)}</datalist>
        <Input label="Date" type="date" max={todayInBengaluru()} required {...binding('date')} />
        <Input label="Category" list={categoryList} required maxLength={80} {...binding('category')} />
        <datalist id={categoryList}>{categories.map((name) => <option key={name} value={name} />)}</datalist>
        <Input label="Amount (INR)" required inputMode="decimal" maxLength={15} {...binding('amount')} />
        <Select label="Expense status" {...binding('is_essential')}>
          <option value="false">Discretionary</option><option value="true">Essential</option>
        </Select>
        <Select label="Meal slot" {...binding('order_meal_slot')}>
          <option value="">None</option>
          {mealSlots.map((slot) => <option key={slot}>{slot}</option>)}
        </Select>
        <label className="grid gap-2 text-sm font-medium">
          Notes
          <textarea className="control h-20 py-2" maxLength={2000} {...binding('notes')} />
        </label>
      </div>
      <fieldset className="min-w-0 space-y-3 border-t border-line pt-3">
        <legend className="pr-2 font-semibold">Itemised receipt <span className="text-sm font-normal text-muted">(optional)</span></legend>
        {items.map((item, index) => (
          <fieldset key={item.id} className="min-w-0 rounded-control border border-line p-3">
            <legend className="px-1 text-sm font-medium">Receipt line {index + 1}</legend>
            {receiptSkus.length > 0 && (
              <Select label="Catalog SKU (optional)" className="mb-3" value={item.sku_code}
                onChange={(event) => {
                  const code = event.target.value
                  const selected = receiptSkus.find((option) => option.sku_code === code)
                  setItems(items.map((row) => row.id === item.id ? {
                    ...row, sku_code: code, item_name: selected?.item_name ?? row.item_name,
                  } : row))
                }}>
                <option value="">Unlinked receipt item</option>
                {receiptSkus.map(({ sku_code, item_name }) => (
                  <option key={sku_code} value={sku_code}>{item_name} · {sku_code}</option>
                ))}
              </Select>
            )}
            <div className="grid gap-3 sm:grid-cols-[2fr_1fr_1fr_1fr_auto] sm:items-end">
              <Input label="Item name" required maxLength={160} {...lineBinding(item, 'item_name')} />
              <Input label="Quantity" required inputMode="decimal" maxLength={13} {...lineBinding(item, 'quantity')} />
              <Input label="Unit" required maxLength={40} {...lineBinding(item, 'unit')} />
              <Input label="Unit price" required inputMode="decimal" maxLength={15} {...lineBinding(item, 'unit_price')} />
              <Button variant="ghost" size="icon" aria-label={`Remove receipt line ${index + 1}`}
                onClick={() => setItems(items.filter((row) => row.id !== item.id))}>
                <Trash2 aria-hidden="true" className="size-4" />
              </Button>
            </div>
          </fieldset>
        ))}
        {items.length > 0 && (
          <div className="grid gap-3 sm:grid-cols-2 sm:items-end">
            <Input label="Delivery fee (INR)" inputMode="decimal" maxLength={15} {...binding('delivery_fee')} />
            <p className="text-sm font-medium text-muted sm:pb-3">
              Receipt total <span className="ml-2 text-ink">{receiptTotal === null ? '—' : formatINR(moneyFromPaise(receiptTotal))}</span>
            </p>
          </div>
        )}
        <Button variant="secondary" disabled={items.length >= 50}
          onClick={() => setItems([...items, { ...blankLine, id: nextId.current++ }])}>
          <Plus aria-hidden="true" className="size-4" /> Add receipt line
        </Button>
      </fieldset>
      {error && <p role="alert" tabIndex={-1} ref={formError} className="rounded-control bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      <div className="flex flex-wrap justify-end gap-2 border-t border-line pt-4">
        <Button variant="secondary" disabled={pending} onClick={onClose}>Cancel</Button>
        <Button type="submit" disabled={pending}>{pending ? 'Saving…' : 'Save expense'}</Button>
      </div>
    </form>
  )
}

export default function ExpenseModal({ open, onClose, ...props }) {
  const [pending, setPending] = useState(false)
  const close = () => { if (!pending) onClose() }
  return (
    <Modal wide id="add-expense" title="Add expense or receipt" open={open} onClose={close}>
      {open && <ExpenseForm {...props} pending={pending} setPending={setPending} onClose={close} />}
    </Modal>
  )
}
