import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'

export function useNotifications() {
  return useQuery({
    queryKey: ['notifications'],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/notifications', { params: { query: { limit: 20 } } })),
    // Reminders are created by the background worker, so poll gently.
    refetchInterval: 60_000,
  })
}

export function useMarkRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string | 'all') =>
      id === 'all'
        ? unwrap(await api.POST('/api/v1/notifications/read-all'))
        : unwrap(
            await api.POST('/api/v1/notifications/{notification_id}/read', {
              params: { path: { notification_id: id } },
            }),
          ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }),
  })
}
