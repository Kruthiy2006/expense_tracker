import { currentMonth, isMonthKey } from './format'

const periodFields = ['month', 'start_date', 'end_date']

export function periodFromSearch(params) {
  const start = params.get('start_date')
  const end = params.get('end_date')
  if (start && end) return { start_date: start, end_date: end }
  const month = params.get('month')
  return { month: isMonthKey(month) ? month : currentMonth() }
}

export function periodSearch(search) {
  const params = new URLSearchParams(search)
  for (const key of [...params.keys()]) {
    if (!periodFields.includes(key)) params.delete(key)
  }
  return params.toString()
}
