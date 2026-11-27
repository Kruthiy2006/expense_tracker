import { apiRequest } from './api'

export const SUGGESTED_QUESTIONS = [
  'Where am I overspending?',
  'How much did I spend on food this month?',
  'What groceries are due this week?',
  'Which grocery platform has the cheapest suggested cart?',
  'How much is left in my Food & Groceries budget?',
  'Can I afford a hypothetical INR 12000 trip?',
]

export function sendAssistantMessage(message, history = [], signal) {
  return apiRequest('/api/assistant/chat', {
    method: 'POST',
    signal,
    timeoutMs: 10000,
    json: { message, history },
  })
}
