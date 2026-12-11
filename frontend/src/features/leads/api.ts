import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'
import type { components, operations } from '@/api/schema'

type S = components['schemas']
export type LeadQuery = NonNullable<operations['list_leads_api_v1_leads_get']['parameters']['query']>

export function useLeads(query: LeadQuery) {
  return useQuery({
    queryKey: ['leads', query],
    queryFn: async () => unwrap(await api.GET('/api/v1/leads', { params: { query } })),
    placeholderData: keepPreviousData,
  })
}

export function useLead(id: string | undefined) {
  return useQuery({
    queryKey: ['leads', id],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/leads/{lead_id}', { params: { path: { lead_id: id! } } })),
    enabled: !!id,
  })
}

export function useSaveLead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: S['LeadCreate'] }) =>
      id
        ? unwrap(await api.PATCH('/api/v1/leads/{lead_id}', { params: { path: { lead_id: id } }, body }))
        : unwrap(await api.POST('/api/v1/leads', { body })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['leads'] }),
  })
}

export function useAssignLead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, ownerId }: { id: string; ownerId: string }) =>
      unwrap(await api.POST('/api/v1/leads/{lead_id}/assign', {
        params: { path: { lead_id: id } }, body: { owner_id: ownerId },
      })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['leads'] }),
  })
}

export function useConvertLead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: S['LeadConvert'] }) =>
      unwrap(await api.POST('/api/v1/leads/{lead_id}/convert', { params: { path: { lead_id: id } }, body })),
    onSuccess: () => {
      for (const key of ['leads', 'accounts', 'contacts', 'deals', 'board', 'timeline']) {
        qc.invalidateQueries({ queryKey: [key] })
      }
    },
  })
}

export function useDeleteLead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) =>
      unwrap(await api.DELETE('/api/v1/leads/{lead_id}', { params: { path: { lead_id: id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['leads'] }),
  })
}
