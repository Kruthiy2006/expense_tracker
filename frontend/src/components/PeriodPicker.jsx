import { CalendarRange } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { formatDate, todayInBengaluru } from '../utils/format'
import { periodFromSearch } from '../utils/period'
import MonthSelect from './MonthSelect'
import Button from './ui/Button'
import Input from './ui/Input'
import Modal from './ui/Modal'

export default function PeriodPicker() {
  const [params, setParams] = useSearchParams()
  const period = periodFromSearch(params)
  const [draft, setDraft] = useState(null)
  const [error, setError] = useState('')
  const custom = Boolean(period.start_date)

  function openRange() {
    setError('')
    if (custom) {
      setDraft({ start: period.start_date, end: period.end_date })
      return
    }
    const start = `${period.month}-01`
    const lastDay = new Date(`${start}T00:00:00Z`)
    lastDay.setUTCMonth(lastDay.getUTCMonth() + 1, 0)
    const end = lastDay.toISOString().slice(0, 10)
    const today = todayInBengaluru()
    setDraft({ start, end: start <= today && today < end ? today : end })
  }

  function applyRange(event) {
    event.preventDefault()
    if (!Number.isFinite(Date.parse(draft.start)) || !Number.isFinite(Date.parse(draft.end))
        || Date.parse(draft.start) > Date.parse(draft.end)) {
      setError('Choose a start date on or before the end date.')
      return
    }
    setParams((previous) => {
      const next = new URLSearchParams(previous)
      next.delete('month')
      next.delete('page')
      next.set('start_date', draft.start)
      next.set('end_date', draft.end)
      return next
    })
    setDraft(null)
  }

  function resetRange() {
    setParams((previous) => {
      const next = new URLSearchParams(previous)
      for (const key of ['start_date', 'end_date', 'page']) next.delete(key)
      return next
    })
    setDraft(null)
  }

  return (
    <>
      {!custom && <MonthSelect />}
      <Button variant="secondary" aria-haspopup="dialog" onClick={openRange}>
        <CalendarRange aria-hidden="true" className="size-4" />
        {custom ? `${formatDate(period.start_date)} – ${formatDate(period.end_date)}` : 'Date range'}
      </Button>
      <Modal title="Choose a date range" open={Boolean(draft)} onClose={() => setDraft(null)}>
        {draft && (
          <form onSubmit={applyRange} className="space-y-4">
            <Input label="Start date" type="date" required value={draft.start}
              onChange={(event) => setDraft({ ...draft, start: event.target.value })} />
            <Input label="End date" type="date" required value={draft.end}
              onChange={(event) => setDraft({ ...draft, end: event.target.value })} />
            {error && <p role="alert" className="text-sm font-medium text-red-700">{error}</p>}
            <div className="flex flex-wrap justify-end gap-2">
              {custom && <Button variant="secondary" onClick={resetRange}>Back to month</Button>}
              <Button type="submit">Apply range</Button>
            </div>
          </form>
        )}
      </Modal>
    </>
  )
}
