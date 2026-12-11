import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'
import type { components } from '@/api/schema'
import type { User } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

type S = components['schemas']

/** Everyone the current user can see (admin: org, manager: team, rep: self). */
export function useUsers() {
  return useQuery({
    queryKey: ['users'],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/users', { params: { query: { limit: 100 } } })).items,
    staleTime: 5 * 60_000,
  })
}

/** id → display name, falling back to "Teammate" for people outside the caller's scope. */
export function useUserName(): (id: string | null | undefined) => string {
  const { data } = useUsers()
  const me = useAuthStore((s) => s.user)
  return (id) => {
    if (!id) return '—'
    if (id === me?.id) return 'You'
    return data?.find((u) => u.id === id)?.full_name ?? 'Teammate'
  }
}

/** People the current user may assign records to: themselves, or their scope for managers/admins. */
export function useAssignableUsers(): User[] {
  const { data } = useUsers()
  const me = useAuthStore((s) => s.user)
  if (!me) return []
  if (me.role === 'sales_rep') return [me]
  return (data ?? []).filter((u) => u.is_active)
}

export function useTeams() {
  return useQuery({
    queryKey: ['teams'],
    queryFn: async () => unwrap(await api.GET('/api/v1/teams')),
  })
}

export function useInvitations(enabled: boolean) {
  return useQuery({
    queryKey: ['invitations'],
    queryFn: async () => unwrap(await api.GET('/api/v1/users/invitations')),
    enabled,
  })
}

export function useInvite() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (body: S['InvitationCreate']) =>
      unwrap(await api.POST('/api/v1/users/invitations', { body })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['invitations'] }),
  })
}

export function useUpdateUser() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: S['UserUpdate'] }) =>
      unwrap(await api.PATCH('/api/v1/users/{user_id}', { params: { path: { user_id: id } }, body })),
    onSuccess: (user) => {
      qc.invalidateQueries({ queryKey: ['users'] })
      const me = useAuthStore.getState().user
      if (me?.id === user.id) useAuthStore.getState().setUser(user)
    },
  })
}

export function useCreateTeam() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (body: S['TeamCreate']) => unwrap(await api.POST('/api/v1/teams', { body })),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['teams'] })
      qc.invalidateQueries({ queryKey: ['users'] })
    },
  })
}
