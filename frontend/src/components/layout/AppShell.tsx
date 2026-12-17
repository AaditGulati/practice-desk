import { NavLink, Outlet, Navigate } from 'react-router-dom'
import {
  ChatCircleDots,
  FileText,
  SignOut,
  UsersThree,
} from '@phosphor-icons/react'
import { useAuth } from '@/context/AuthContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { FirmSwitcher } from './FirmSwitcher'
import { ClientSwitcher } from './ClientSwitcher'
import { Spinner } from '@/components/ui/Spinner'
import { Button } from '@/components/ui/Button'

const nav = [
  { to: '/app/clients', label: 'Clients', icon: UsersThree },
  { to: '/app/documents', label: 'Documents', icon: FileText },
  { to: '/app/chat', label: 'Chat', icon: ChatCircleDots },
]

export function AppShell() {
  const { user, loading: authLoading, logout } = useAuth()
  const { firms, loading: wsLoading, firm, client } = useWorkspace()

  if (authLoading || (user && wsLoading && !firms.length)) {
    return (
      <div className="flex min-h-screen items-center justify-center gap-2 text-sm text-muted">
        <Spinner /> Loading workspace…
      </div>
    )
  }

  if (!user) return <Navigate to="/login" replace />
  if (!firms.length) return <Navigate to="/onboarding/firm" replace />

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-40 border-b border-line bg-surface/95 backdrop-blur-sm">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-4 px-4 sm:px-6">
          <div className="flex shrink-0 items-baseline gap-2">
            <span className="font-serif text-lg font-semibold tracking-tight text-ink">Practice Desk</span>
          </div>

          <nav className="hidden items-center gap-1 md:flex">
            {nav.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `inline-flex items-center gap-1.5 rounded-btn px-3 py-1.5 text-sm transition-colors ${
                    isActive ? 'bg-canvas font-medium text-ink' : 'text-muted hover:text-ink'
                  }`
                }
              >
                <Icon size={16} weight="bold" />
                {label}
              </NavLink>
            ))}
          </nav>

          <div className="ml-auto flex min-w-0 items-center gap-3">
            <div className="hidden items-center gap-3 border-r border-line pr-3 sm:flex">
              <FirmSwitcher />
              <ClientSwitcher />
            </div>
            <div className="hidden text-right lg:block">
              <p className="truncate text-xs font-medium text-ink">{user.full_name || user.email}</p>
              <p className="truncate text-[10px] text-muted">
                {firm?.name || '—'} / {client?.name || '—'}
              </p>
            </div>
            <Button type="button" variant="ghost" className="!px-2" onClick={() => void logout()} aria-label="Sign out">
              <SignOut size={18} weight="bold" />
            </Button>
          </div>
        </div>

        <div className="flex items-center gap-3 border-t border-line px-4 py-2 sm:hidden">
          <FirmSwitcher />
          <ClientSwitcher />
        </div>

        <nav className="flex gap-1 overflow-x-auto border-t border-line px-2 py-1 md:hidden">
          {nav.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `inline-flex items-center gap-1.5 whitespace-nowrap rounded-btn px-3 py-1.5 text-sm ${
                  isActive ? 'bg-canvas font-medium text-ink' : 'text-muted'
                }`
              }
            >
              <Icon size={16} weight="bold" />
              {label}
            </NavLink>
          ))}
        </nav>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">
        <Outlet />
      </main>
    </div>
  )
}
