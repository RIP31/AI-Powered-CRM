import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { jsonResponse } from '@/test/utils'
import { useAuthStore } from '@/stores/auth'

import { authFetch, refreshAccessToken } from './client'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ accessToken: 'old-token', user: null, status: 'authenticated' })
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

const request = () => new Request('http://localhost/api/v1/leads')
const authHeader = (call: number) =>
  (fetchMock.mock.calls[call][0] as Request).headers.get('Authorization')

describe('authFetch', () => {
  it('sends the access token', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ items: [] }))
    await authFetch(request())
    expect(authHeader(0)).toBe('Bearer old-token')
  })

  it('refreshes once on 401 and retries with the new token', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ detail: 'expired' }, 401))
      .mockResolvedValueOnce(jsonResponse({ access_token: 'new-token', token_type: 'bearer', expires_in: 900 }))
      .mockResolvedValueOnce(jsonResponse({ items: [] }))

    const response = await authFetch(request())

    expect(response.status).toBe(200)
    expect(fetchMock.mock.calls[1][0]).toBe('/api/v1/auth/refresh')
    expect(authHeader(2)).toBe('Bearer new-token')
    expect(useAuthStore.getState().accessToken).toBe('new-token')
  })

  it('signs the user out when the refresh fails', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ detail: 'expired' }, 401))
      .mockResolvedValueOnce(jsonResponse({ detail: 'reuse detected' }, 401))

    const response = await authFetch(request())

    expect(response.status).toBe(401)
    expect(useAuthStore.getState().status).toBe('anonymous')
    expect(useAuthStore.getState().accessToken).toBeNull()
  })

  it('does not try to refresh after a failed login', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: 'Incorrect email or password' }, 401))
    await authFetch(new Request('http://localhost/api/v1/auth/login', { method: 'POST' }))
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})

describe('refreshAccessToken', () => {
  it('shares one request between concurrent callers (refresh tokens rotate)', async () => {
    let resolve!: (r: Response) => void
    fetchMock.mockReturnValueOnce(new Promise((r) => (resolve = r)))
    const a = refreshAccessToken()
    const b = refreshAccessToken()
    resolve(jsonResponse({ access_token: 'shared', token_type: 'bearer', expires_in: 900 }))
    expect(await a).toBe('shared')
    expect(await b).toBe('shared')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
