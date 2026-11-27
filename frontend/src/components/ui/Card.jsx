export default function Card({ as: Element = 'div', className = '', ...props }) {
  return (
    <Element
      className={`min-w-0 rounded-panel border border-line bg-surface shadow-panel ${className}`}
      {...props}
    />
  )
}
