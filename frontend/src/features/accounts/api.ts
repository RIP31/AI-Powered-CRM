import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'
import type { components, operations } from '@/api/schema'

type S = components['schemas']
export type AccountQuery = NonNullable<operations['list_accounts_api_v1_accounts_get']['parameters']['query']>

export function useAccounts(query: AccountQuery) {
  return useQuery({
    queryKey: ['accounts', query],
    queryFn: async () => unwrap(await api.GET('/api/v1/accounts', { params: { query } })),
    placeholderData: keepPreviousData,
  })
}

export function useAccount(id: string | undefined) {
  return useQuery({
    queryKey: ['accounts', id],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/accounts/{account_id}', { params: { path: { account_id: id! } } })),
    enabled: !!id,
  })
}

export function useSaveAccount() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: S['AccountCreate'] }) =>
      id
        ? unwrap(await api.PATCH('/api/v1/accounts/{account_id}', { params: { path: { account_id: id } }, body }))
        : unwrap(await api.POST('/api/v1/accounts', { body })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['accounts'] }),
  })
}

export function useDeleteAccount() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) =>
      unwrap(await api.DELETE('/api/v1/accounts/{account_id}', { params: { path: { account_id: id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['accounts'] }),
  })
}
