import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'
import type { components } from '@/api/schema'
import type { EmailDraftRequest } from '@/api/types'

export function useAIStatus() {
  return useQuery({
    queryKey: ['ai-status'],
    queryFn: async () => unwrap(await api.GET('/api/v1/ai/status')),
    staleTime: 5 * 60_000,
  })
}

export function useDraftEmail() {
  return useMutation({
    mutationFn: async (body: EmailDraftRequest) =>
      unwrap(await api.POST('/api/v1/ai/email-drafts', { body })),
  })
}

/** Who an email about this record goes to (the record's own address; null if it has none). */
export function useRecipient(entityType: EmailDraftRequest['entity_type'], entityId: string, enabled: boolean) {
  return useQuery({
    queryKey: ['email-recipient', entityType, entityId],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/email/recipient', {
        params: { query: { entity_type: entityType, entity_id: entityId } },
      })).email,
    enabled,
  })
}

/** Email the record's contact through the CRM; it is also logged as an email activity. */
export function useSendEmail() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (body: components['schemas']['SendToRecordRequest']) =>
      unwrap(await api.POST('/api/v1/email/send', { body })),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['timeline'] })
      qc.invalidateQueries({ queryKey: ['leads'] })
    },
  })
}
