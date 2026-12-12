import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth'
import { jsonResponse, renderRoutes } from '@/test/utils'

import { ForgotPasswordPage } from './ForgotPasswordPage'
import { ResetPasswordPage } from './ResetPasswordPage'

const fetchMock = vi.fn<typeof fetch>()
const routes = [
  { path: '/forgot-password', element: <ForgotPasswordPage /> },
  { path: '/reset-password', element: <ResetPasswordPage /> },
  { path: '/login', element: <p>login page</p> },
]

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ accessToken: null, user: null, status: 'anonymous' })
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

const sentBody = async () => (fetchMock.mock.calls[0][0] as Request).clone().json()

describe('ForgotPasswordPage', () => {
  it('asks for a link and shows the same message whatever the answer', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: 'ok' }, 202))
    renderRoutes(routes, '/forgot-password')
    await userEvent.type(screen.getByLabelText('Email'), 'ada@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Send reset link' }))
    expect(await screen.findByRole('status')).toHaveTextContent('If an account uses ada@example.com')
    expect(await sentBody()).toEqual({ email: 'ada@example.com' })
  })
})

describe('ResetPasswordPage', () => {
  it('needs a token', () => {
    renderRoutes(routes, '/reset-password')
    expect(screen.getByRole('alert')).toHaveTextContent('incomplete')
  })

  it('checks the passwords match before calling the API', async () => {
    renderRoutes(routes, '/reset-password?token=tok-123456789')
    await userEvent.type(screen.getByLabelText('New password'), 'a-long-new-password')
    await userEvent.type(screen.getByLabelText('Repeat new password'), 'something-else-here')
    await userEvent.click(screen.getByRole('button', { name: 'Set new password' }))
    expect(await screen.findByText("Passwords don't match")).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('sets the new password with the token from the link', async () => {
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }))
    renderRoutes(routes, '/reset-password?token=tok-123456789')
    await userEvent.type(screen.getByLabelText('New password'), 'a-long-new-password')
    await userEvent.type(screen.getByLabelText('Repeat new password'), 'a-long-new-password')
    await userEvent.click(screen.getByRole('button', { name: 'Set new password' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Your password has been changed')
    expect(await sentBody()).toEqual({ token: 'tok-123456789', password: 'a-long-new-password' })
  })

  it('explains an expired link', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: 'This reset link is invalid or has expired' }, 401))
    renderRoutes(routes, '/reset-password?token=tok-123456789')
    await userEvent.type(screen.getByLabelText('New password'), 'a-long-new-password')
    await userEvent.type(screen.getByLabelText('Repeat new password'), 'a-long-new-password')
    await userEvent.click(screen.getByRole('button', { name: 'Set new password' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('invalid or has expired')
    expect(screen.getByRole('link', { name: 'Get a new link' })).toBeInTheDocument()
  })
})
