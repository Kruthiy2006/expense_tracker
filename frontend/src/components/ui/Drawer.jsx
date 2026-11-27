import Dialog from './Dialog'

export default function Drawer({
  side = 'right', className = '', bodyClassName = 'p-5 sm:p-6', children, ...props
}) {
  const position = side === 'left'
    ? 'left-0 right-auto w-[min(22rem,92vw)] border-r'
    : 'right-0 left-auto w-full max-w-[26rem] border-l'

  return (
    <Dialog
      {...props}
      className={`fixed inset-y-0 m-0 h-dvh max-h-none ${position} ${className}`}
      headerClassName="min-h-(--header-height)"
    >
      <div className={`flex flex-1 flex-col ${bodyClassName}`}>{children}</div>
    </Dialog>
  )
}
