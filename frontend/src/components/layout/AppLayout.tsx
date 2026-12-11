import {
  BarChart3,
  Building2,
  CheckSquare,
  KanbanSquare,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  Target,
  Users,
  UsersRound,
  X,
} from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router'

import { logout } from '@/features/auth/api'
import { NotificationBell } from '@/features/notifications/NotificationBell'
import { cn } from '@/lib/cn'
import { humanize } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/leads', label: 'Leads', icon: Target },
  { to: '/accounts', label: 'Accounts', icon: Building2 },
  { to: '/contacts', label: 'Contacts', icon: UsersRound },
  { to: '/pipeline', label: 'Pipeline', icon: KanbanSquare },
  { to: '/tasks', label: 'Tasks', icon: CheckSquare },
  { to: '/reports', label: 'Reports', icon: BarChart3 },
]
const ADMIN_NAV = [{ to: '/users', label: 'Users & teams', icon: Users }]

function NavItems({ onNavigate }: { onNavigate?: () => void }) {
  const role = useAuthStore((s) => s.user?.role)
  const items = [...NAV, ...(role === 'admin' || role === 'manager' ? ADMIN_NAV : []),
    { to: '/settings', label: 'Settings', icon: Settings }]
  return (
    <nav className="flex flex-col gap-1 p-3" aria-label="Main">
      {items.map(({ to, label, icon: Icon, ...rest }) => (
        <NavLink
          key={to}
          to={to}
          end={'end' in rest}
          onClick={onNavigate}
          className={({ isActive }) =>
            cn(
              'flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium',
              isActive ? 'bg-brand-50 text-brand-700' : 'text-slate-600 hover:bg-slate-100',
            )
          }
        >
          <Icon className="size-4" aria-hidden />
          {label}
        </NavLink>
      ))}
    </nav>
  )
}

export function AppLayout() {
  const user = useAuthStore((s) => s.user)
  const navigate = useNavigate()
  const [mobileOpen, setMobileOpen] = useState(false)

  const brand = (
    <div className="flex h-14 items-center gap-2 border-b border-slate-200 px-5">
      <div className="flex size-7 items-center justify-center rounded-md bg-brand-600 text-sm font-bold text-white">
        C
      </div>
      <span className="font-semibold">AI CRM</span>
    </div>
  )

  return (
    <div className="flex min-h-full">
      <aside className="hidden w-60 shrink-0 border-r border-slate-200 bg-white lg:block">
        {brand}
        <NavItems />
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 bg-white shadow-xl">
            <div className="flex items-center justify-between pr-3">
              {brand}
              <button type="button" aria-label="Close menu" onClick={() => setMobileOpen(false)}>
                <X className="size-5" />
              </button>
            </div>
            <NavItems onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-8">
          <button
            type="button"
            className="rounded-md p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
            aria-label="Open menu"
            onClick={() => setMobileOpen(true)}
          >
            <Menu className="size-5" />
          </button>
          <div className="ml-auto flex items-center gap-3">
            <NotificationBell />
            <div className="hidden text-right sm:block">
              <p className="text-sm font-medium">{user?.full_name}</p>
              <p className="text-xs text-slate-500">{user && humanize(user.role)}</p>
            </div>
            <button
              type="button"
              className="rounded-md p-2 text-slate-600 hover:bg-slate-100"
              aria-label="Sign out"
              onClick={async () => {
                await logout()
                navigate('/login')
              }}
            >
              <LogOut className="size-5" />
            </button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
