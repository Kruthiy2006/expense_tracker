import { CircleCheck, Radio, RefreshCw } from 'lucide-react'
import Button from './ui/Button'
import ErrorState from './ui/ErrorState'
import Skeleton from './ui/Skeleton'

const statusDetails = {
  checking: { label: 'Checking API', dot: 'bg-slate-400' },
  connected: { label: 'API connected', dot: 'bg-brand' },
  disconnected: { label: 'API unavailable', dot: 'bg-red-600' },
}

export function ApiStatusButton({ status, onClick }) {
  const { label, dot } = statusDetails[status]

  return (
    <button
      type="button"
      aria-haspopup="dialog"
      aria-controls="api-dialog"
      onClick={onClick}
      className="flex min-h-11 w-full items-center gap-2.5 rounded-control px-3 text-left text-sm font-medium text-muted hover:bg-slate-100 hover:text-ink"
    >
      <Radio aria-hidden="true" className="size-4 shrink-0" />
      <span role="status" className="flex-1">{label}</span>
      <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${dot}`} />
    </button>
  )
}

export default function ApiConnection({ status, error, retry }) {
  const checking = status === 'checking'

  return (
    <div className="grid gap-4">
      <div>
        {checking && (
          <div role="status" className="grid gap-3">
            <p className="text-sm font-medium">Checking the backend…</p>
            <Skeleton className="w-3/4" />
          </div>
        )}
        {status === 'disconnected' && (
          <ErrorState
            title="Backend unavailable"
            description={`${error?.message ?? 'The backend did not respond.'} Check that FastAPI is running, then retry.`}
          />
        )}
        {status === 'connected' && (
          <>
            <p role="status" className="flex items-center gap-2 text-sm font-semibold text-brand-strong">
              <CircleCheck aria-hidden="true" className="size-[1.125rem]" /> Backend connected
            </p>
            <p className="mt-2 text-sm leading-relaxed text-muted">The API health endpoint responded successfully.</p>
          </>
        )}
      </div>
      <Button
        variant="secondary"
        className="justify-self-start aria-disabled:opacity-60"
        aria-disabled={checking}
        onClick={checking ? undefined : retry}
      >
        <RefreshCw aria-hidden="true" className="size-4" /> Check again
      </Button>
    </div>
  )
}
