import { apiRequest } from './api'

const budgetPath = (params) => `/api/budget?${new URLSearchParams(params)}`

export function fetchBudget(params, signal) {
  return apiRequest(budgetPath(params), { signal, cache: 'no-store' })
}

export function putBudget(month, payload, signal) {
  return apiRequest(budgetPath({ month }), { method: 'PUT', json: payload, signal })
}

export function previewCalibration() {
  return apiRequest('/api/budget/auto-calibrate', { method: 'POST' })
}
