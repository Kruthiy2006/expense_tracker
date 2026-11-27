import { Sparkles } from 'lucide-react'
import useExpenseQuery from '../hooks/useExpenseQuery'
import { fetchInsights } from '../services/insights'
import { formatINR } from '../utils/format'
import { SeverityBadge } from './InsightCard'
import WorkspaceLink from './WorkspaceLink'
import { buttonStyles } from './ui/Button'
import Card from './ui/Card'
import Skeleton from './ui/Skeleton'

export default function RecentInsights() {
  const { data, error, isLoading } = useExpenseQuery(fetchInsights, { limit: 3 })
  return (
    <Card as="section" className="space-y-3 p-4 sm:p-5" aria-labelledby="recent-insights">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 id="recent-insights" className="flex items-center gap-2 font-semibold">
          <Sparkles aria-hidden="true" className="size-[1.125rem] text-accent" /> Recent insights
        </h3>
        <WorkspaceLink to="/insights" className={buttonStyles('secondary')}>View all insights</WorkspaceLink>
      </div>
      {isLoading && <div role="status"><span className="sr-only">Loading recent insights</span><Skeleton /></div>}
      {error && <p className="text-sm text-muted">Recent insights are temporarily unavailable.</p>}
      {data?.active.length === 0 && <p className="text-sm text-muted">You have no active insights.</p>}
      {data?.active.length > 0 && (
        <ul className="divide-y divide-line text-sm">
          {data.active.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span className="font-medium">{item.title}</span>
              <div className="flex flex-wrap items-center gap-2">
                {item.potential_savings !== null && <span className="text-brand-strong">{formatINR(item.potential_savings)} estimated</span>}
                <SeverityBadge level={item.severity} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
