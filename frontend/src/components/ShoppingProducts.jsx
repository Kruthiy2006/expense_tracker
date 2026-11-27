import { Minus, Plus, ShoppingBasket } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import { formatDate, formatINR, formatNumber } from '../utils/format'
import Button from './ui/Button'
import Card from './ui/Card'
import EmptyState from './ui/EmptyState'
import Select from './ui/Select'

const units = { GRAM: 'g', MILLILITER: 'ml', EACH: 'pc' }
const unitPrice = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 6 })

function Quantity({ item, disabled, onChange }) {
  const id = useId()
  const [value, setValue] = useState(String(item.quantity))
  const [invalid, setInvalid] = useState(false)

  useEffect(() => setValue(String(item.quantity)), [item.quantity])

  function apply(number) {
    const next = Number(number)
    if (!/^\d+$/.test(String(number)) || next < 1 || next > 9999) {
      setInvalid(true)
      setValue(String(item.quantity))
      return
    }
    setInvalid(false)
    setValue(String(item.quantity))
    if (next !== item.quantity) onChange({ quantity: next })
  }

  return (
    <div className="grid gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">Original-size packs</label>
      <div className="flex items-center gap-1.5">
        <Button size="icon" variant="secondary" aria-label={`Decrease quantity for ${item.item_name}`}
          disabled={disabled || item.quantity <= 1} onClick={() => apply(item.quantity - 1)}>
          <Minus className="size-4" aria-hidden="true" />
        </Button>
        <input id={id} type="text" inputMode="numeric" maxLength={4} className="control w-16 px-1 text-center"
          aria-label={`Original-size packs for ${item.item_name}`}
          disabled={disabled} value={value} onChange={(event) => setValue(event.target.value)}
          onBlur={() => { if (!disabled) apply(value) }}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault()
              event.currentTarget.blur()
            }
          }} />
        <Button size="icon" variant="secondary" aria-label={`Increase quantity for ${item.item_name}`}
          disabled={disabled || item.quantity >= 9999} onClick={() => apply(item.quantity + 1)}>
          <Plus className="size-4" aria-hidden="true" />
        </Button>
      </div>
      {invalid && <p role="alert" className="text-xs text-red-800">Enter a whole number from 1 to 9,999.</p>}
    </div>
  )
}

function SuggestedProduct({ item, quote, platform, editable, busy, update }) {
  const unit = units[item.base_unit]
  const selected = quote?.items.find((row) => row.anchor_sku_code === item.sku_code)
  const unavailable = quote?.unavailable_skus.includes(item.sku_code)
  const local = item.choices.filter((choice) => choice.available_platforms.includes(platform))

  return (
    <li className="grid gap-3 px-4 py-4 sm:px-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold break-words">{item.item_name}</p>
          <p className="mt-1 text-sm text-muted">
            {formatNumber(item.package_quantity)} {unit} per original pack
            {item.next_predicted_due_date && <> · Estimated {formatDate(item.next_predicted_due_date)}</>}
          </p>
        </div>
        {editable && (
          <label className="flex min-h-9 items-center gap-2 text-sm font-medium">
            <input type="checkbox" className="size-4 accent-brand-strong" checked={item.is_included} disabled={busy}
              aria-label={`Include ${item.item_name}`} onChange={(event) => update({ is_included: event.target.checked })} />
            Include
          </label>
        )}
      </div>
      {editable ? (
        <div className="grid items-start gap-3 sm:grid-cols-[auto_minmax(0,1fr)]">
          <Quantity item={item} disabled={busy} onChange={update} />
          <Select label="Brand and package" value={item.preferred_sku_code ?? ''} disabled={busy}
            onChange={(event) => update({ preferred_sku_code: event.target.value || null })}>
            <option value="">Best available equivalent</option>
            {item.choices.map((choice) => (
              <option key={choice.sku_code} value={choice.sku_code}>
                {choice.item_name} · {formatNumber(choice.package_quantity)} {unit}
                {platform && !choice.available_platforms.includes(platform) ? ' · unavailable here' : ''}
              </option>
            ))}
          </Select>
        </div>
      ) : (
        <p className="text-sm font-medium text-muted">{formatNumber(item.quantity)} suggested {item.quantity === 1 ? 'pack' : 'packs'}</p>
      )}
      {selected ? (
        <div className="flex flex-wrap items-start justify-between gap-2 rounded-control bg-brand-soft px-3 py-2 text-sm">
          <div className="min-w-0">
            <p className="font-medium break-words">{selected.item_name}</p>
            <p className="mt-0.5 text-xs text-muted">
              {formatNumber(selected.package_count)} × {formatNumber(selected.package_quantity)} {unit} · {formatINR(selected.package_price)} per pack · {unitPrice.format(selected.price_per_base_unit)} / {unit}
            </p>
          </div>
          <p className="shrink-0 font-semibold text-brand-strong tabular-nums">{formatINR(selected.subtotal)}</p>
        </div>
      ) : unavailable ? (
        <p className="rounded-control bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {local.length ? 'Choose an in-stock option for this platform.' : 'This product family is unavailable on this platform.'}
        </p>
      ) : null}
    </li>
  )
}

export default function ShoppingProducts({ cart, quote, busy, changeItem }) {
  const title = cart.id ? 'Draft items' : 'Suggested products'
  return (
    <Card as="section" className="min-w-0">
      <div className="border-b border-line px-4 py-4 sm:px-5">
        <h3 className="font-semibold">{title}</h3>
        <p className="mt-1 text-sm text-muted">
          {cart.id ? 'Change pack counts, choose a brand, or exclude items.' : 'Based on estimated repurchase dates and recent pack quantities.'}
        </p>
      </div>
      {cart.items.length ? (
        <ul className="divide-y divide-line">
          {cart.items.map((item) => (
            <SuggestedProduct key={item.sku_code} item={item} quote={quote} platform={cart.selected_platform}
              editable={Boolean(cart.id)} busy={busy} update={(changes) => changeItem(item.sku_code, changes)} />
          ))}
        </ul>
      ) : <EmptyState icon={ShoppingBasket} title="No products due soon"
        description="When a recurring product is estimated to be due, it can appear here." />}
    </Card>
  )
}
