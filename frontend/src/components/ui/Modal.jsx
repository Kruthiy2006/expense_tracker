import Dialog from './Dialog'

export default function Modal({ children, wide = false, ...props }) {
  return (
    <Dialog
      {...props}
      className={`fixed inset-0 m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] rounded-panel border ${wide ? 'max-w-3xl' : 'max-w-md'}`}
    >
      <div className="p-5 sm:p-6">{children}</div>
    </Dialog>
  )
}
