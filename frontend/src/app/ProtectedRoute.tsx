import { Navigate, Outlet, useLocation } from 'react-router'

import type { Role } from '@/api/types'
import { Spinner } from '@/components/ui/States'
import { useAuthStore } from '@/stores/auth'

/** Renders child routes only for signed-in users (optionally with one of `roles`). */
export function ProtectedRoute({ roles }: { roles?: Role[] }) {
  const status = useAuthStore((s) => s.status)
  const user = useAuthStore((s) => s.user)
  const location = useLocation()

  if (status === 'unknown') return <Spinner label="Loading your workspace" />
  if (status === 'anonymous' || !user) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  }
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />
  return <Outlet />
}

/** Login/register pages: signed-in users go straight to the app. */
export function PublicOnlyRoute() {
  const status = useAuthStore((s) => s.status)
  if (status === 'unknown') return <Spinner />
  if (status === 'authenticated') return <Navigate to="/" replace />
  return <Outlet />
}
