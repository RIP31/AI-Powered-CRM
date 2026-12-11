import { create } from 'zustand'

import type { User } from '@/api/types'

type Status = 'unknown' | 'authenticated' | 'anonymous'

interface AuthState {
  /** Short-lived access token. Kept in memory only, never in localStorage. */
  accessToken: string | null
  user: User | null
  status: Status
  setToken: (token: string) => void
  setUser: (user: User) => void
  clear: () => void
}

export const useAuthStore = create<AuthState>((set) => ({
  accessToken: null,
  user: null,
  status: 'unknown',
  setToken: (accessToken) => set({ accessToken }),
  setUser: (user) => set({ user, status: 'authenticated' }),
  clear: () => set({ accessToken: null, user: null, status: 'anonymous' }),
}))
