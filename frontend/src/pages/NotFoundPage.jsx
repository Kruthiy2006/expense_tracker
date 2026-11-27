import { FileQuestion } from 'lucide-react'
import WorkspaceLink from '../components/WorkspaceLink'
import { buttonStyles } from '../components/ui/Button'
import Card from '../components/ui/Card'
import EmptyState from '../components/ui/EmptyState'

export default function NotFoundPage() {
  return (
    <Card>
      <EmptyState
        icon={FileQuestion}
        title="This page could not be found"
        description="Choose a section from the navigation or return to Overview."
        action={<WorkspaceLink to="/" className={buttonStyles('primary')}>Back to Overview</WorkspaceLink>}
        className="min-h-64"
      />
    </Card>
  )
}
