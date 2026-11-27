import { CalendarDays } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { currentMonth, formatMonth, isMonthKey, recentMonths } from '../utils/format'
import Select from './ui/Select'

export default function MonthSelect() {
  const [params, setParams] = useSearchParams()
  const requested = params.get('month')
  const selected = isMonthKey(requested) ? requested : currentMonth()
  const months = [...new Set([...recentMonths(12), selected])].sort().reverse()

  return (
    <Select
      label="Month"
      hideLabel
      icon={CalendarDays}
      className="w-full sm:w-44"
      name="month"
      value={selected}
      onChange={(event) => setParams((current) => {
        const next = new URLSearchParams(current)
        next.set('month', event.target.value)
        next.delete('start_date')
        next.delete('end_date')
        next.delete('page')
        return next
      }, { preventScrollReset: true })}
    >
      {months.map((month) => <option key={month} value={month}>{formatMonth(month)}</option>)}
    </Select>
  )
}
