import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'
import type { components, operations } from '@/api/schema'

type S = components['schemas']
export type TaskQuery = NonNullable<operations['list_tasks_api_v1_tasks_get']['parameters']['query']>

export function useTasks(query: TaskQuery) {
  return useQuery({
    queryKey: ['tasks', query],
    queryFn: async () => unwrap(await api.GET('/api/v1/tasks', { params: { query } })),
    placeholderData: keepPreviousData,
  })
}

export function useSaveTask() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: S['TaskCreate'] | S['TaskUpdate'] }) =>
      id
        ? unwrap(await api.PATCH('/api/v1/tasks/{task_id}', { params: { path: { task_id: id } }, body }))
        : unwrap(await api.POST('/api/v1/tasks', { body: body as S['TaskCreate'] })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['tasks'] }),
  })
}

export function useCompleteTask() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) =>
      unwrap(await api.POST('/api/v1/tasks/{task_id}/complete', { params: { path: { task_id: id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['tasks'] }),
  })
}
