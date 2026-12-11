import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'

export function useModelCard(enabled = true) {
  return useQuery({
    queryKey: ['scoring-model'],
    queryFn: async () => unwrap(await api.GET('/api/v1/scoring/model')),
    staleTime: Infinity,
    enabled,
  })
}

export function useRescore() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async () => unwrap(await api.POST('/api/v1/scoring/rescore')),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['leads'] }),
  })
}
