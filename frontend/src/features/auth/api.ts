import { useMutation } from '@tanstack/react-query'

import { api, refreshAccessToken, unwrap } from '@/api/client'
import type { components } from '@/api/schema'
import { queryClient } from '@/app/queryClient'
import { useAuthStore } from '@/stores/auth'

type S = components['schemas']

async function loadCurrentUser(): Promise<void> {
  const user = unwrap(await api.GET('/api/v1/auth/me'))
  useAuthStore.getState().setUser(user)
}

async function startSession(token: string): Promise<void> {
  useAuthStore.getState().setToken(token)
  await loadCurrentUser()
}

/** On page load: if the refresh cookie is still valid, restore the session silently. */
export async function bootstrapSession(): Promise<void> {
  const token = await refreshAccessToken()
  if (!token) {
    useAuthStore.getState().clear()
    return
  }
  try {
    await loadCurrentUser()
  } catch {
    useAuthStore.getState().clear()
  }
}

export function useLogin() {
  return useMutation({
    mutationFn: async (body: S['LoginRequest']) => {
      const { access_token } = unwrap(await api.POST('/api/v1/auth/login', { body }))
      await startSession(access_token)
    },
  })
}

export function useRegister() {
  return useMutation({
    mutationFn: async (body: S['RegisterRequest']) => {
      const { access_token } = unwrap(await api.POST('/api/v1/auth/register', { body }))
      await startSession(access_token)
    },
  })
}

export function useAcceptInvitation() {
  return useMutation({
    mutationFn: async (body: S['AcceptInvitationRequest']) => {
      const { access_token } = unwrap(
        await api.POST('/api/v1/auth/accept-invitation', { body }),
      )
      await startSession(access_token)
    },
  })
}

export function useForgotPassword() {
  return useMutation({
    mutationFn: async (body: S['ForgotPasswordRequest']) =>
      unwrap(await api.POST('/api/v1/auth/forgot-password', { body })),
  })
}

export function useResetPassword() {
  return useMutation({
    mutationFn: async (body: S['ResetPasswordRequest']) => {
      unwrap(await api.POST('/api/v1/auth/reset-password', { body }))
    },
  })
}

/** Change your own password. Other sessions end; this one continues with a new token. */
export function useChangePassword() {
  return useMutation({
    mutationFn: async (body: S['ChangePasswordRequest']) => {
      const { access_token } = unwrap(await api.POST('/api/v1/auth/change-password', { body }))
      useAuthStore.getState().setToken(access_token)
    },
  })
}

export async function logout(): Promise<void> {
  try {
    await api.POST('/api/v1/auth/logout')
  } finally {
    useAuthStore.getState().clear()
    queryClient.clear()
  }
}
