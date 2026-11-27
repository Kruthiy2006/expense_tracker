import { useEffect, useState } from 'react'

// Keep request stable between renders. It receives an AbortSignal for cancellation.
export default function useApiRequest(request, revision = 0) {
  const [attempt, setAttempt] = useState(0)
  const [settled, setSettled] = useState(null)
  const result = settled?.request === request && settled.attempt === attempt && settled.revision === revision
    ? settled
    : null

  useEffect(() => {
    const controller = new AbortController()

    async function run() {
      try {
        const data = await request(controller.signal)
        if (!controller.signal.aborted) setSettled({ request, attempt, revision, data, error: null })
      } catch (error) {
        if (!controller.signal.aborted) setSettled({ request, attempt, revision, data: null, error })
      }
    }

    run()
    return () => controller.abort()
  }, [attempt, request, revision])

  return {
    data: result?.data ?? null,
    error: result?.error ?? null,
    isLoading: result === null,
    retry: () => setAttempt((previous) => previous + 1),
  }
}
