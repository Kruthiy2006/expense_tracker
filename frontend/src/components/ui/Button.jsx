const variants = {
  primary: 'border-brand-strong bg-brand-strong text-white hover:bg-emerald-800',
  secondary: 'border-line bg-surface text-ink hover:bg-slate-50',
  ghost: 'border-transparent bg-transparent text-muted hover:bg-slate-100 hover:text-ink',
}

const sizes = { regular: 'px-3.5', icon: 'size-11 px-0', compact: 'px-1.5 sm:px-2' }

export function buttonStyles(variant = 'primary', className = '', size = 'regular') {
  return `inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-control border text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-60 ${variants[variant]} ${sizes[size]} ${className}`
}

export default function Button({ type = 'button', variant, className, size, ...props }) {
  return <button type={type} className={buttonStyles(variant, className, size)} {...props} />
}
