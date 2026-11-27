import { CircleAlert } from 'lucide-react'
import Button from './Button'

export default function ErrorState({ title = 'Something went wrong', description, onRetry, retryLabel = 'Check again' }) {
  return (
    <div className="grid justify-items-start gap-3 rounded-control border border-red-200 bg-red-50 p-4">
      <div role="alert" className="flex items-start gap-2">
        <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-red-700" />
        <div>
          <p className="text-sm font-semibold text-red-900">{title}</p>
          {description && <p className="mt-1 text-sm text-red-800">{description}</p>}
        </div>
      </div>
      {onRetry && <Button variant="secondary" onClick={onRetry}>{retryLabel}</Button>}
    </div>
  )
}
