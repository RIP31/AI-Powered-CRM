import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'
import type { components, operations } from '@/api/schema'

type S = components['schemas']
export type ContactQuery = NonNullable<operations['list_contacts_api_v1_contacts_get']['parameters']['query']>

export function useContacts(query: ContactQuery, enabled = true) {
  return useQuery({
    queryKey: ['contacts', query],
    queryFn: async () => unwrap(await api.GET('/api/v1/contacts', { params: { query } })),
    placeholderData: keepPreviousData,
    enabled,
  })
}

export function useContact(id: string | undefined) {
  return useQuery({
    queryKey: ['contacts', id],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/contacts/{contact_id}', { params: { path: { contact_id: id! } } })),
    enabled: !!id,
  })
}

export function useSaveContact() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: S['ContactCreate'] }) =>
      id
        ? unwrap(await api.PATCH('/api/v1/contacts/{contact_id}', { params: { path: { contact_id: id } }, body }))
        : unwrap(await api.POST('/api/v1/contacts', { body })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['contacts'] }),
  })
}

export function useDeleteContact() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) =>
      unwrap(await api.DELETE('/api/v1/contacts/{contact_id}', { params: { path: { contact_id: id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['contacts'] }),
  })
}
