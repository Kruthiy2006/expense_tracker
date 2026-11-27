import { useId } from 'react'
import Card from './Card'

export default function ChartContainer({ title, description, action, children }) {
  const titleId = useId()

  return (
    <Card as="section" aria-labelledby={titleId} className="flex flex-col p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 id={titleId} className="font-semibold">{title}</h3>
          {description && <p className="mt-1 text-sm text-muted">{description}</p>}
        </div>
        {action}
      </div>
      <div className="mt-4 grid min-h-48 flex-1 rounded-control border border-line bg-canvas">
        {children}
      </div>
    </Card>
  )
}
