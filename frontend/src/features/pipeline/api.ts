import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'
import type { components, operations } from '@/api/schema'
import type { PipelineBoard } from '@/api/types'

type S = components['schemas']
export type DealQuery = NonNullable<operations['list_deals_api_v1_deals_get']['parameters']['query']>

export function usePipelines() {
  return useQuery({
    queryKey: ['pipelines'],
    queryFn: async () => unwrap(await api.GET('/api/v1/pipelines')),
    staleTime: 5 * 60_000,
  })
}

export function useBoard(pipelineId: string | undefined, ownerId?: string) {
  return useQuery({
    queryKey: ['board', pipelineId, ownerId ?? null],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/pipelines/{pipeline_id}/board', {
        params: { path: { pipeline_id: pipelineId! }, query: { owner_id: ownerId } },
      })),
    enabled: !!pipelineId,
  })
}

export function useDeals(query: DealQuery, enabled = true) {
  return useQuery({
    queryKey: ['deals', query],
    queryFn: async () => unwrap(await api.GET('/api/v1/deals', { params: { query } })),
    placeholderData: keepPreviousData,
    enabled,
  })
}

export function useDeal(id: string | undefined) {
  return useQuery({
    queryKey: ['deals', id],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/deals/{deal_id}', { params: { path: { deal_id: id! } } })),
    enabled: !!id,
  })
}

export function useStageHistory(id: string | undefined) {
  return useQuery({
    queryKey: ['deals', id, 'history'],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/deals/{deal_id}/stage-history', { params: { path: { deal_id: id! } } })),
    enabled: !!id,
  })
}

export function useSaveDeal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: S['DealCreate'] }) =>
      id
        ? unwrap(await api.PATCH('/api/v1/deals/{deal_id}', { params: { path: { deal_id: id } }, body }))
        : unwrap(await api.POST('/api/v1/deals', { body })),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['deals'] })
      qc.invalidateQueries({ queryKey: ['board'] })
    },
  })
}

/**
 * Move a deal to another stage. The board updates optimistically so drag-and-drop feels
 * instant, and rolls back if the server refuses (e.g. a lost stage without a reason).
 */
export function useMoveStage(boardKey?: unknown[]) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: S['MoveStage'] }) =>
      unwrap(await api.POST('/api/v1/deals/{deal_id}/move-stage', { params: { path: { deal_id: id } }, body })),
    onMutate: async ({ id, body }) => {
      if (!boardKey) return undefined
      await qc.cancelQueries({ queryKey: boardKey })
      const previous = qc.getQueryData<PipelineBoard>(boardKey)
      if (previous) qc.setQueryData(boardKey, moveDealOnBoard(previous, id, body.stage_id))
      return { previous }
    },
    onError: (_error, _vars, context) => {
      if (boardKey && context?.previous) qc.setQueryData(boardKey, context.previous)
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['board'] })
      qc.invalidateQueries({ queryKey: ['deals'] })
    },
  })
}

/** Pure helper: the board after moving one deal to another stage (totals recomputed). */
export function moveDealOnBoard(board: PipelineBoard, dealId: string, toStageId: string): PipelineBoard {
  const deal = board.columns.flatMap((c) => c.deals).find((d) => d.id === dealId)
  if (!deal || deal.stage_id === toStageId) return board
  const amount = Number(deal.amount)
  return {
    ...board,
    columns: board.columns.map((column) => {
      const probability = Number(column.stage.win_probability)
      if (column.stage.id === deal.stage_id) {
        const total = Number(column.total_amount) - amount
        return {
          ...column,
          deals: column.deals.filter((d) => d.id !== dealId),
          deal_count: column.deal_count - 1,
          total_amount: total.toFixed(2),
          weighted_amount: (total * probability).toFixed(2),
        }
      }
      if (column.stage.id === toStageId) {
        const total = Number(column.total_amount) + amount
        return {
          ...column,
          deals: [{ ...deal, stage_id: toStageId }, ...column.deals],
          deal_count: column.deal_count + 1,
          total_amount: total.toFixed(2),
          weighted_amount: (total * probability).toFixed(2),
        }
      }
      return column
    }),
  }
}
