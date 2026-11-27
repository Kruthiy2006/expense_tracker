function scaledValue(value, wholeDigits, decimalPlaces) {
  const pattern = new RegExp(`^\\d{1,${wholeDigits}}(?:\\.\\d{1,${decimalPlaces}})?$`)
  if (!pattern.test(value)) return null
  const [whole, fraction = ''] = value.split('.')
  return BigInt(whole + fraction.padEnd(decimalPlaces, '0'))
}

export function moneyInPaise(value) {
  return scaledValue(value, 12, 2)
}

export function receiptLineTotal(quantity, unitPrice) {
  const thousandths = scaledValue(quantity, 9, 3)
  const price = moneyInPaise(unitPrice)
  if (!thousandths || price === null) return null
  return (thousandths * price + 500n) / 1000n
}

export function moneyFromPaise(value) {
  return `${value / 100n}.${String(value % 100n).padStart(2, '0')}`
}
