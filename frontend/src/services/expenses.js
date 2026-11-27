import { apiRequest } from './api'

function get(path, params, signal) {
  const query = new URLSearchParams(params).toString()
  return apiRequest(query ? `${path}?${query}` : path, { signal, cache: 'no-store' })
}

export function fetchDashboard(period, signal) {
  return get('/api/dashboard', period, signal)
}

export function fetchLifestyle(period, signal) {
  return get('/api/lifestyle', period, signal)
}

export function fetchTransactions(filters, signal) {
  return get('/api/transactions', filters, signal)
}

export function fetchTransaction(id, signal) {
  return get(`/api/transactions/${id}`, {}, signal)
}

export function addExpense(payload) {
  return apiRequest('/api/transactions', { method: 'POST', json: payload })
}

export function expenseErrorMessage(error) {
  const detail = error?.details?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map(({ msg }) => msg).filter(Boolean).join(' ')
  return error?.message ?? 'Try again in a moment.'
}
