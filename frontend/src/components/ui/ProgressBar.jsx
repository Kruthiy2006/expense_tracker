export default function ProgressBar({ label, value, max = 100, valueLabel }) {
  return (
    <div className="grid gap-2">
      <div className="flex justify-between gap-3 text-sm">
        <span className="font-medium">{label}</span>
        {valueLabel && <span aria-hidden="true" className="text-muted">{valueLabel}</span>}
      </div>
      <progress className="progress-track" aria-label={label} aria-valuetext={valueLabel} max={max} value={value} />
    </div>
  )
}
