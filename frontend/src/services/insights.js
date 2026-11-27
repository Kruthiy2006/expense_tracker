import { apiRequest } from './api'

export function fetchInsights(params, signal) {
  const query = new URLSearchParams(params).toString()
  return apiRequest(query ? `/api/insights?${query}` : '/api/insights', { signal, cache: 'no-store' })
}

export function applyCap(insight) {
  return apiRequest(`/api/insights/${insight.id}/apply`, {
    method: 'POST', json: { confirm: true, amount: insight.action.amount },
  })
}

export function dismissInsight(insight) {
  return apiRequest(`/api/insights/${insight.id}/dismiss`, { method: 'POST' })
}
