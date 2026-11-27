import { apiBaseUrl } from '../utils/config'

export class ApiError extends Error {
  constructor(message, { status, details, cause } = {}) {
    super(message, { cause })
    this.name = 'ApiError'
    this.status = status
    this.details = details
  }
}

export async function apiRequest(path, { signal, json, timeoutMs = 5000, headers, ...options } = {}) {
  const controller = new AbortController()
  const cancel = () => controller.abort(signal.reason)
  if (signal?.aborted) cancel()
  else signal?.addEventListener('abort', cancel, { once: true })

  let timedOut = false
  const timeout = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)

  try {
    const requestHeaders = new Headers(headers)
    if (!requestHeaders.has('Accept')) requestHeaders.set('Accept', 'application/json')
    if (json !== undefined) {
      requestHeaders.set('Content-Type', 'application/json')
      options.body = JSON.stringify(json)
    }
    const response = await fetch(`${apiBaseUrl}${path}`, {
      ...options,
      headers: requestHeaders,
      signal: controller.signal,
    })
    const rawBody = await response.text()
    let body = rawBody || null
    if (rawBody && /[/+]json\b/i.test(response.headers.get('content-type') ?? '')) {
      try {
        body = JSON.parse(rawBody)
      } catch (cause) {
        if (response.ok) throw new ApiError('The API returned invalid JSON.', { status: response.status, cause })
      }
    }
    if (!response.ok) {
      throw new ApiError(`The request failed (HTTP ${response.status}).`, {
        status: response.status,
        details: body,
      })
    }
    return body
  } catch (cause) {
    if (signal?.aborted || cause instanceof ApiError) throw cause
    const message = timedOut ? 'The API took too long to respond.' : 'Could not reach the API.'
    throw new ApiError(message, { cause })
  } finally {
    clearTimeout(timeout)
    signal?.removeEventListener('abort', cancel)
  }
}

export async function fetchHealth(signal) {
  const health = await apiRequest('/api/health', { signal, cache: 'no-store' })
  if (health?.status !== 'ok') {
    throw new ApiError('The API returned an unexpected health response.')
  }
  return health
}
