import { screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'

import { useAuthStore } from '@/stores/auth'
import { renderRoutes, testUser } from '@/test/utils'

import { ProtectedRoute } from './ProtectedRoute'

const routes = [
  { path: '/login', element: <p>login page</p> },
  {
    element: <ProtectedRoute />,
    children: [
      { path: '/', element: <p>dashboard</p> },
      { element: <ProtectedRoute roles={['admin']} />, children: [{ path: '/users', element: <p>users</p> }] },
    ],
  },
]

beforeEach(() => useAuthStore.setState({ accessToken: null, user: null, status: 'unknown' }))

describe('ProtectedRoute', () => {
  it('waits while the session is being restored', () => {
    renderRoutes(routes, '/')
    expect(screen.getByRole('status')).toHaveTextContent('Loading your workspace')
  })

  it('sends anonymous visitors to login, remembering where they were going', () => {
    useAuthStore.setState({ status: 'anonymous' })
    const { router } = renderRoutes(routes, '/users')
    expect(screen.getByText('login page')).toBeInTheDocument()
    expect(router.state.location.state).toEqual({ from: '/users' })
  })

  it('shows the page to signed-in users', () => {
    useAuthStore.getState().setUser(testUser())
    renderRoutes(routes, '/')
    expect(screen.getByText('dashboard')).toBeInTheDocument()
  })

  it('redirects users without the required role', () => {
    useAuthStore.getState().setUser(testUser({ role: 'sales_rep' }))
    renderRoutes(routes, '/users')
    expect(screen.getByText('dashboard')).toBeInTheDocument()
    expect(screen.queryByText('users')).not.toBeInTheDocument()
  })
})
