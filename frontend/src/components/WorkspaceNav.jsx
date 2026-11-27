import { NavLink, useLocation } from 'react-router-dom'
import { navigation } from '../navigation'
import { periodSearch } from '../utils/period'

export default function WorkspaceNav({ onNavigate }) {
  const { pathname, search } = useLocation()

  return (
    <nav aria-label="Workspace">
      <ul className="grid gap-1">
        {navigation.map(({ path, title, icon: Icon }) => (
          <li key={path}>
            <NavLink
              to={{ pathname: path, search: pathname === path ? search : periodSearch(search) }}
              end
              onClick={onNavigate}
              className={({ isActive }) => `flex min-h-11 items-center gap-3 rounded-control px-3 text-sm font-medium ${
                isActive ? 'bg-brand-soft font-semibold text-brand-strong' : 'text-muted hover:bg-slate-100 hover:text-ink'
              }`}
            >
              <Icon aria-hidden="true" className="size-[1.125rem] shrink-0" />
              {title}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}
