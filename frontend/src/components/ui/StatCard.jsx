import Card from './Card'

export default function StatCard({ label, value, icon: Icon, tone = 'brand', description }) {
  const iconTone = tone === 'accent' ? 'bg-accent-soft text-accent' : 'bg-brand-soft text-brand-strong'

  return (
    <Card className="p-4 min-[360px]:max-sm:p-2.5 sm:p-5">
      <div className="flex items-center gap-3 min-[360px]:max-sm:flex-col min-[360px]:max-sm:items-start min-[360px]:max-sm:gap-2">
        <span className={`grid size-9 shrink-0 place-items-center rounded-control ${iconTone}`}>
          <Icon aria-hidden="true" className="size-[1.125rem]" />
        </span>
        <p className="text-sm font-medium text-muted">{label}</p>
      </div>
      <p className="mt-3 text-[1.625rem] leading-none font-semibold tracking-tight tabular-nums">
        {value ?? <><span aria-hidden="true">—</span><span className="sr-only">Data unavailable</span></>}
      </p>
      {description && <p className="mt-2 text-sm text-muted">{description}</p>}
    </Card>
  )
}
