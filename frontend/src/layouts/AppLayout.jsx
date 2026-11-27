import { ChevronDown, Menu, Sparkles, UserRound } from 'lucide-react'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { matchPath, Outlet, useLocation } from 'react-router-dom'
import ApiConnection, { ApiStatusButton } from '../components/ApiConnection'
import AssistantDrawer from '../components/AssistantDrawer'
import Brand from '../components/Brand'
import WorkspaceNav from '../components/WorkspaceNav'
import Button from '../components/ui/Button'
import Drawer from '../components/ui/Drawer'
import Modal from '../components/ui/Modal'
import useBackendHealth from '../hooks/useBackendHealth'
import { navigation } from '../navigation'
import { FINANCE_CURRENCY, FINANCE_TIME_ZONE } from '../utils/format'

export default function AppLayout() {
  const { pathname } = useLocation()
  const title = navigation.find(({ path }) => matchPath(path, pathname))?.title ?? 'Page not found'
  const mainRef = useRef(null)
  const lastPath = useRef(pathname)
  const [selection, setSelection] = useState(null)
  const [expenseRevision, setExpenseRevision] = useState(0)
  const panel = selection?.pathname === pathname ? selection.name : null
  const health = useBackendHealth()

  function open(name) {
    setSelection({ name, pathname })
  }

  function close() {
    setSelection(null)
  }

  useLayoutEffect(() => {
    document.title = `${title} | FinPulse AI`
    if (lastPath.current !== pathname) {
      lastPath.current = pathname
      setSelection(null)
      window.scrollTo(0, 0)
      mainRef.current.focus({ preventScroll: true })
    }
  }, [pathname, title])

  useEffect(() => {
    const desktop = window.matchMedia('(min-width: 64rem)')
    const closeMobile = (event) => {
      if (event.matches) setSelection((current) => current?.name === 'navigation' ? null : current)
    }
    desktop.addEventListener('change', closeMobile)
    return () => desktop.removeEventListener('change', closeMobile)
  }, [])

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[var(--sidebar-width)_minmax(0,1fr)]">
      <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-control focus:bg-surface focus:p-3 focus:text-ink">
        Skip to content
      </a>
      <aside className="sticky top-0 hidden h-dvh flex-col overflow-y-auto border-r border-line bg-surface lg:flex">
        <div className="flex min-h-(--header-height) items-center border-b border-line px-5">
          <Brand />
        </div>
        <div className="p-4">
          <p aria-hidden="true" className="mb-2 px-3 text-xs font-semibold tracking-wider text-muted uppercase">Workspace</p>
          <WorkspaceNav />
        </div>
        <div className="mt-auto border-t border-line p-4">
          <ApiStatusButton status={health.status} onClick={() => open('api')} />
        </div>
      </aside>
      <div className="min-w-0">
        <header className="sticky top-0 z-10 border-b border-line bg-surface">
          <div className="mx-auto flex min-h-(--header-height) max-w-[90rem] items-center justify-between gap-2 px-3 sm:gap-4 sm:px-6 lg:px-8">
            <div className="flex min-w-0 items-center gap-2 sm:gap-3">
              <Button
                variant="ghost"
                size="icon"
                className="lg:hidden"
                aria-label="Open navigation"
                aria-haspopup="dialog"
                aria-controls="workspace-navigation"
                aria-expanded={panel === 'navigation'}
                onClick={() => open('navigation')}
              >
                <Menu aria-hidden="true" className="size-5" />
              </Button>
              <div className="min-w-0">
                <p className="mb-0.5 text-xs leading-none font-semibold text-brand-strong lg:hidden">FinPulse AI</p>
                <h1 className="text-base leading-tight font-semibold sm:text-lg">{title}</h1>
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-2 sm:gap-4">
              <Button aria-haspopup="dialog" aria-controls="assistant-drawer" onClick={() => open('assistant')}>
                <Sparkles aria-hidden="true" className="size-4" />
                <span className="hidden sm:inline">Ask FinPulse AI</span>
                <span className="sm:hidden">Ask AI</span>
              </Button>
              <div className="hidden h-7 w-px bg-line sm:block" aria-hidden="true" />
              <Button
                variant="ghost"
                size="compact"
                aria-label="Demo user profile"
                aria-haspopup="dialog"
                aria-controls="profile-dialog"
                onClick={() => open('profile')}
              >
                <span className="grid size-8 place-items-center rounded-full bg-accent-soft text-accent">
                  <UserRound aria-hidden="true" className="size-4" />
                </span>
                <span className="hidden sm:inline">Demo user</span>
                <ChevronDown aria-hidden="true" className="hidden size-4 text-muted sm:block" />
              </Button>
            </div>
          </div>
        </header>
        <main
          id="main-content"
          ref={mainRef}
          tabIndex={-1}
          className="mx-auto max-w-[90rem] scroll-mt-(--header-height) px-4 pt-6 pb-10 focus-visible:outline-offset-[-3px] sm:px-6 lg:px-8 lg:pt-8"
        >
          <Outlet context={{ expenseRevision, refreshExpenses: () => setExpenseRevision((value) => value + 1) }} />
        </main>
      </div>

      <Drawer id="workspace-navigation" side="left" title="Navigation" open={panel === 'navigation'} onClose={close}>
        <div className="mb-6"><Brand /></div>
        <WorkspaceNav onNavigate={close} />
        <div className="mt-auto border-t border-line pt-4">
          <ApiStatusButton status={health.status} onClick={() => open('api')} />
        </div>
      </Drawer>
      <AssistantDrawer open={panel === 'assistant'} onClose={close} />
      <Modal id="profile-dialog" title="Demo user profile" open={panel === 'profile'} onClose={close}>
        <div className="flex items-center gap-3">
          <span className="grid size-11 place-items-center rounded-control bg-accent-soft text-accent">
            <UserRound aria-hidden="true" className="size-5" />
          </span>
          <div>
            <p className="font-semibold">Demo user</p>
            <p className="text-sm text-muted">Demo workspace</p>
          </div>
        </div>
        <dl className="mt-5 grid grid-cols-[auto_1fr] gap-x-5 gap-y-3 border-t border-line pt-4 text-sm">
          <dt className="text-muted">Currency</dt><dd className="text-right font-medium">{FINANCE_CURRENCY}</dd>
          <dt className="text-muted">Time zone</dt><dd className="text-right font-medium">{FINANCE_TIME_ZONE}</dd>
        </dl>
      </Modal>
      <Modal id="api-dialog" title="Backend connection" open={panel === 'api'} onClose={close}>
        <ApiConnection {...health} />
      </Modal>
    </div>
  )
}
