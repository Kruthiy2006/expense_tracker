import { X } from 'lucide-react'
import { useId, useLayoutEffect, useRef } from 'react'
import Button from './Button'

export default function Dialog({
  id, open, onClose, title, children, className, headerClassName = '', contentClassName = 'min-h-full',
}) {
  const dialogRef = useRef(null)
  const titleId = useId()

  useLayoutEffect(() => {
    const dialog = dialogRef.current
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
  }, [open])

  return (
    <dialog
      ref={dialogRef}
      id={id}
      aria-labelledby={titleId}
      className={`border-line bg-surface text-ink shadow-xl ${className}`}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div className={`flex flex-col ${contentClassName}`}>
        <div className={`flex items-center justify-between gap-4 border-b border-line px-5 py-3 ${headerClassName}`}>
          <h2 id={titleId} className="text-lg font-semibold">{title}</h2>
          <Button variant="ghost" size="icon" aria-label="Close dialog" onClick={onClose}>
            <X aria-hidden="true" className="size-5" />
          </Button>
        </div>
        {children}
      </div>
    </dialog>
  )
}
