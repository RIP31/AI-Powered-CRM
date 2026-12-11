import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth'
import { jsonResponse, renderRoutes, testUser } from '@/test/utils'

import { LoginPage } from './LoginPage'

const fetchMock = vi.fn<typeof fetch>()
const routes = [
  { path: '/login', element: <LoginPage /> },
  { path: '/', element: <p>dashboard</p> },
]

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ accessToken: null, user: null, status: 'anonymous' })
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

describe('LoginPage', () => {
  it('validates before calling the API', async () => {
    renderRoutes(routes, '/login')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Enter a valid email')).toBeInTheDocument()
    expect(screen.getByText('Enter your password')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('shows the server message when sign-in fails', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: 'Incorrect email or password' }, 401))
    renderRoutes(routes, '/login')
    await userEvent.type(screen.getByLabelText('Email'), 'ada@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect email or password')
  })

  it('signs in, loads the user and goes to the dashboard', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ access_token: 't', token_type: 'bearer', expires_in: 900 }))
      .mockResolvedValueOnce(jsonResponse(testUser()))
    renderRoutes(routes, '/login')
    await userEvent.type(screen.getByLabelText('Email'), 'ada@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'a-very-long-password')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByText('dashboard')).toBeInTheDocument()
    await waitFor(() => expect(useAuthStore.getState().user?.email).toBe('ada@example.com'))
    expect(useAuthStore.getState().accessToken).toBe('t')
  })
})
