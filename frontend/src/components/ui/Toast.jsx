import { CheckCircle2, CircleAlert, Info, X } from 'lucide-react'
import Button from './Button'

const icons = { success: CheckCircle2, error: CircleAlert, info: Info }
const tones = { success: 'text-brand-strong', error: 'text-red-700', info: 'text-accent' }

export default function Toast({ message, tone = 'info', onDismiss }) {
  const Icon = icons[tone]

  return (
    <div className="flex items-center gap-3 rounded-panel border border-line bg-surface p-3 shadow-panel">
      <p role={tone === 'error' ? 'alert' : 'status'} className="flex flex-1 items-center gap-2 text-sm">
        <Icon aria-hidden="true" className={`size-5 shrink-0 ${tones[tone]}`} />
        {message}
      </p>
      {onDismiss && (
        <Button variant="ghost" size="icon" aria-label="Dismiss notification" onClick={onDismiss}>
          <X aria-hidden="true" className="size-4" />
        </Button>
      )}
    </div>
  )
}
