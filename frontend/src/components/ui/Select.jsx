import { ChevronDown } from 'lucide-react'
import { useId } from 'react'

export default function Select({ label, hideLabel = false, icon: Icon, id, className = '', children, ...props }) {
  const generatedId = useId()
  const selectId = id ?? generatedId

  return (
    <div className={`grid gap-2 ${className}`}>
      <label htmlFor={selectId} className={hideLabel ? 'sr-only' : 'text-sm font-medium'}>{label}</label>
      <div className="relative">
        {Icon && <Icon aria-hidden="true" className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted" />}
        <select
          {...props}
          id={selectId}
          className={`control appearance-none pr-9 font-medium ${Icon ? 'pl-9' : ''}`}
        >
          {children}
        </select>
        <ChevronDown aria-hidden="true" className="pointer-events-none absolute end-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
      </div>
    </div>
  )
}
