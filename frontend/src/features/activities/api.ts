import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'
import type { components } from '@/api/schema'

type S = components['schemas']
export type TimelineParent = 'leads' | 'contacts' | 'accounts' | 'deals'

export function useTimeline(parent: TimelineParent, id: string | undefined) {
  return useQuery({
    queryKey: ['timeline', parent, id],
    queryFn: async () => {
      const query = { limit: 50 }
      switch (parent) {
        case 'leads':
          return unwrap(await api.GET('/api/v1/leads/{lead_id}/timeline', { params: { path: { lead_id: id! }, query } }))
        case 'contacts':
          return unwrap(await api.GET('/api/v1/contacts/{contact_id}/timeline', { params: { path: { contact_id: id! }, query } }))
        case 'accounts':
          return unwrap(await api.GET('/api/v1/accounts/{account_id}/timeline', { params: { path: { account_id: id! }, query } }))
        case 'deals':
          return unwrap(await api.GET('/api/v1/deals/{deal_id}/timeline', { params: { path: { deal_id: id! }, query } }))
      }
    },
    enabled: !!id,
  })
}

export function useLogActivity() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (body: S['ActivityCreate']) => unwrap(await api.POST('/api/v1/activities', { body })),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['timeline'] })
      qc.invalidateQueries({ queryKey: ['leads'] }) // activity count feeds the lead score
    },
  })
}
