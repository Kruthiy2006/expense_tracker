import { Inbox } from 'lucide-react'

export default function EmptyState({ icon: Icon = Inbox, title, description, action, className = '' }) {
  return (
    <div className={`flex flex-col items-center justify-center gap-2 px-5 py-7 text-center ${className}`}>
      <span className="mb-1 grid size-11 place-items-center rounded-control border border-line bg-surface text-muted">
        <Icon aria-hidden="true" className="size-[1.125rem]" />
      </span>
      <p className="text-sm font-semibold text-ink">{title}</p>
      {description && <p className="max-w-sm text-sm leading-relaxed text-muted">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}
