import { apiRequest } from './api'

export function fetchSmartCart(_, signal) {
  return apiRequest('/api/smart-cart', { signal, cache: 'no-store' })
}

export function generateDraft() {
  return apiRequest('/api/smart-cart/draft', { method: 'POST' })
}

export function saveCart(id, selection) {
  return apiRequest(`/api/smart-cart/${id}`, { method: 'PUT', json: selection })
}

export function approveCart(cart) {
  return apiRequest('/api/smart-cart/approve', {
    method: 'POST', json: { cart_id: cart.id, quote_token: cart.quote_token, confirm: true },
  })
}
