import { useId } from 'react'

export default function Input({ label, hint, error, id, className = '', ...props }) {
  const generatedId = useId()
  const inputId = id ?? generatedId
  const description = error || hint

  return (
    <div className="grid min-w-0 gap-2">
      <label htmlFor={inputId} className="text-sm font-medium">{label}</label>
      <input
        {...props}
        id={inputId}
        className={`control ${error ? 'border-red-600' : ''} ${className}`}
        aria-invalid={error ? true : props['aria-invalid']}
        aria-describedby={[props['aria-describedby'], description && `${inputId}-description`].filter(Boolean).join(' ') || undefined}
      />
      {description && (
        <p id={`${inputId}-description`} className={`text-sm ${error ? 'text-red-700' : 'text-muted'}`}>
          {description}
        </p>
      )}
    </div>
  )
}
