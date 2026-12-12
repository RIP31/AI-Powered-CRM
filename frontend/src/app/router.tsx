import { createBrowserRouter } from 'react-router'

import { AppLayout } from '@/components/layout/AppLayout'
import { LoginPage } from '@/features/auth/LoginPage'

import { NotFoundPage } from './NotFoundPage'
import { ProtectedRoute, PublicOnlyRoute } from './ProtectedRoute'

// Pages load on demand so the first screen (usually login or dashboard) stays small.
const page = <M,>(load: () => Promise<M>, pick: (m: M) => React.ComponentType) => ({
  lazy: async () => ({ Component: pick(await load()) }),
})

export const router = createBrowserRouter([
  {
    element: <PublicOnlyRoute />,
    children: [
      { path: '/login', element: <LoginPage /> },
      { path: '/register', ...page(() => import('@/features/auth/RegisterPage'), (m) => m.RegisterPage) },
    ],
  },
  // Reachable signed in or not: the link comes from an email.
  {
    path: '/forgot-password',
    ...page(() => import('@/features/auth/ForgotPasswordPage'), (m) => m.ForgotPasswordPage),
  },
  {
    path: '/reset-password',
    ...page(() => import('@/features/auth/ResetPasswordPage'), (m) => m.ResetPasswordPage),
  },
  {
    path: '/accept-invitation',
    ...page(() => import('@/features/auth/AcceptInvitationPage'), (m) => m.AcceptInvitationPage),
  },
  {
    element: <ProtectedRoute />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { index: true, ...page(() => import('@/features/dashboard/DashboardPage'), (m) => m.DashboardPage) },
          { path: 'leads', ...page(() => import('@/features/leads/LeadsPage'), (m) => m.LeadsPage) },
          { path: 'leads/import', ...page(() => import('@/features/imports/LeadImportPage'), (m) => m.LeadImportPage) },
          { path: 'leads/:id', ...page(() => import('@/features/leads/LeadDetailPage'), (m) => m.LeadDetailPage) },
          { path: 'accounts', ...page(() => import('@/features/accounts/AccountsPage'), (m) => m.AccountsPage) },
          { path: 'accounts/:id', ...page(() => import('@/features/accounts/AccountDetailPage'), (m) => m.AccountDetailPage) },
          { path: 'contacts', ...page(() => import('@/features/contacts/ContactsPage'), (m) => m.ContactsPage) },
          { path: 'contacts/:id', ...page(() => import('@/features/contacts/ContactDetailPage'), (m) => m.ContactDetailPage) },
          { path: 'pipeline', ...page(() => import('@/features/pipeline/PipelinePage'), (m) => m.PipelinePage) },
          { path: 'deals/:id', ...page(() => import('@/features/pipeline/DealDetailPage'), (m) => m.DealDetailPage) },
          { path: 'reports', ...page(() => import('@/features/reports/ReportsPage'), (m) => m.ReportsPage) },
          { path: 'tasks', ...page(() => import('@/features/tasks/TasksPage'), (m) => m.TasksPage) },
          { path: 'settings', ...page(() => import('@/features/settings/SettingsPage'), (m) => m.SettingsPage) },
          {
            element: <ProtectedRoute roles={['admin', 'manager']} />,
            children: [{ path: 'users', ...page(() => import('@/features/users/UsersPage'), (m) => m.UsersPage) }],
          },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
])
