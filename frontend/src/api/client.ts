import createClient from 'openapi-fetch'

import { useAuthStore } from '@/stores/auth'

import { toApiError } from './errors'
import type { paths } from './schema'
import type { TokenResponse } from './tokens'

const AUTH_PATHS = ['/api/v1/auth/login', '/api/v1/auth/register', '/api/v1/auth/refresh',
  '/api/v1/auth/accept-invitation', '/api/v1/auth/forgot-password', '/api/v1/auth/reset-password']

let refreshInFlight: Promise<string | null> | null = null

/**
 * Exchange the httpOnly refresh cookie for a new access token.
 * Concurrent callers share one request, because the server rotates the refresh token on use
 * and a second parallel refresh would look like token reuse.
 */
export function refreshAccessToken(): Promise<string | null> {
  refreshInFlight ??= (async () => {
    try {
      const response = await fetch('/api/v1/auth/refresh', {
        method: 'POST',
        credentials: 'same-origin',
      })
      if (!response.ok) return null
      const body = (await response.json()) as TokenResponse
      useAuthStore.getState().setToken(body.access_token)
      return body.access_token
    } catch {
      return null
    } finally {
      refreshInFlight = null
    }
  })()
  return refreshInFlight
}

/** fetch() that adds the bearer token and, on a 401, refreshes once and retries. */
export async function authFetch(input: Request): Promise<Response> {
  const retry = input.clone()
  const token = useAuthStore.getState().accessToken
  if (token) input.headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(input)

  const path = new URL(input.url, window.location.origin).pathname
  if (response.status !== 401 || AUTH_PATHS.includes(path)) return response

  const newToken = await refreshAccessToken()
  if (!newToken) {
    useAuthStore.getState().clear()
    return response
  }
  retry.headers.set('Authorization', `Bearer ${newToken}`)
  return fetch(retry)
}

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: authFetch,
  credentials: 'same-origin',
})

/** Throw an ApiError for a failed openapi-fetch result, otherwise return its data. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || !result.response.ok) {
    throw toApiError(result.response.status, result.error)
  }
  return result.data as T
}
