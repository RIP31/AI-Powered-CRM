import { useMutation, useQuery } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'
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
