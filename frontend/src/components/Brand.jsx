import { Activity } from 'lucide-react'
import WorkspaceLink from './WorkspaceLink'

export default function Brand() {
  return (
    <WorkspaceLink to="/" className="inline-flex items-center gap-3 rounded-control">
      <span className="grid size-9 place-items-center rounded-control bg-brand text-white">
        <Activity aria-hidden="true" className="size-[1.3125rem]" strokeWidth={2.25} />
      </span>
      <span className="text-lg font-bold tracking-tight">FinPulse <span className="text-brand-strong">AI</span></span>
    </WorkspaceLink>
  )
}
