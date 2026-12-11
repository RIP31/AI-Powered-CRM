import { describe, expect, it } from 'vitest'

import type { PipelineBoard } from '@/api/types'

import { moveDealOnBoard } from './api'

const stage = (id: string, p: string) => ({
  id, name: id, position: 0, win_probability: p, is_won: false, is_lost: false,
})
const deal = (id: string, stageId: string, amount: string) => ({
  id, name: id, account_id: null, contact_id: null, pipeline_id: 'p', stage_id: stageId, amount,
  currency: 'USD', expected_close_date: null, status: 'open' as const, closed_at: null,
  lost_reason: null, owner_id: 'u', created_at: '', updated_at: '',
})

const board: PipelineBoard = {
  pipeline: { id: 'p', name: 'Sales', is_default: true, stages: [] },
  columns: [
    { stage: stage('a', '0.10'), deals: [deal('d1', 'a', '1000.00')], deal_count: 1,
      total_amount: '1000.00', weighted_amount: '100.00' },
    { stage: stage('b', '0.50'), deals: [deal('d2', 'b', '500.00')], deal_count: 1,
      total_amount: '500.00', weighted_amount: '250.00' },
  ],
}

describe('moveDealOnBoard', () => {
  it('moves the deal and recomputes both columns', () => {
    const next = moveDealOnBoard(board, 'd1', 'b')
    const [a, b] = next.columns
    expect(a.deals).toHaveLength(0)
    expect(a.deal_count).toBe(0)
    expect(a.total_amount).toBe('0.00')
    expect(b.deals.map((d) => d.id)).toEqual(['d1', 'd2'])
    expect(b.deals[0].stage_id).toBe('b')
    expect(b.total_amount).toBe('1500.00')
    expect(b.weighted_amount).toBe('750.00')
  })

  it('leaves the board alone for a no-op move', () => {
    expect(moveDealOnBoard(board, 'd1', 'a')).toBe(board)
    expect(moveDealOnBoard(board, 'missing', 'b')).toBe(board)
  })
})
