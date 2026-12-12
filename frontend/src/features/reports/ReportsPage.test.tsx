import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth'
import { jsonResponse, renderWithProviders, testUser } from '@/test/utils'

import { periodStart } from './api'
import { ReportsPage } from './ReportsPage'

const period = { start: '2026-09-13', end: '2026-12-11' }
const figures = (won: number) => ({
  won_revenue: won, won_deals: 3, lost_deals: 1, win_rate: 0.75, avg_deal_size: won / 3,
  avg_sales_cycle_days: 21.4, new_leads: 40, converted_leads: 10, lead_conversion_rate: 0.25,
})
const bodies: Record<string, unknown> = {
  summary: {
    period, previous_period: period, current: figures(30000), previous: figures(20000),
    open_deals: 12, open_pipeline: 90000, weighted_pipeline: 41000, currencies: ['USD', 'EUR'],
  },
  revenue: { period, months: [{ month: '2026-12-01', won_revenue: 30000, won_deals: 3, lost_deals: 1 }] },
  funnel: {
    period, pipeline_id: 'p', pipeline_name: 'Sales', deals: 5, won: 2, lost: 1,
    stages: [{ stage_id: 's1', name: 'Prospecting', position: 0, configured_probability: 0.1, reached: 5, closed_after_reaching: 3, historical_win_rate: 0.67 }],
  },
  'leads-by-source': { period, sources: [{ source: 'cold_call', leads: 8, converted: 2, conversion_rate: 0.25, won_revenue: 5000 }] },
  'rep-performance': {
    period,
    reps: [{ user_id: 'r1', full_name: 'Rita Rep', open_deals: 2, open_pipeline: 1, weighted_pipeline: 500, won_revenue: 30000, won_deals: 3, lost_deals: 1, win_rate: 0.75, activities: 9 }],
  },
  forecast: {
    as_of: '2026-12-11', commit_threshold: 0.75, total_pipeline: 9000, total_weighted: 4000, total_committed: 2000,
    buckets: [
      { key: 'overdue', label: 'Overdue', month: null, deals: 1, pipeline: 1000, weighted: 100, committed: 0, won: 0 },
      { key: '2026-12-01', label: 'Dec 2026', month: '2026-12-01', deals: 2, pipeline: 8000, weighted: 3900, committed: 2000, won: 700 },
    ],
  },
}

const fetchMock = vi.fn<typeof fetch>()
const requested = () => fetchMock.mock.calls.map((c) => new URL((c[0] as Request).url))

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
  fetchMock.mockImplementation(async (input) => {
    const name = new URL((input as Request).url).pathname.split('/').pop() ?? ''
    return jsonResponse(bodies[name])
  })
  useAuthStore.getState().setToken('t')
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

describe('ReportsPage', () => {
  it('shows KPIs with comparisons, the currency warning and the leaderboard', async () => {
    useAuthStore.getState().setUser(testUser({ role: 'manager' }))
    renderWithProviders(<ReportsPage />)

    const tile = (await screen.findByText('Won revenue', { selector: 'p' })).parentElement as HTMLElement
    expect(within(tile).getByText('$30,000')).toBeInTheDocument()
    expect(within(tile).getByText('+50% vs previous period')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('USD, EUR')
    expect(await screen.findByText('Rita Rep')).toBeInTheDocument()
    expect(screen.getByText('Team leaderboard')).toBeInTheDocument()
    expect(screen.getByText('Cold call')).toBeInTheDocument()
  })

  it('does not ask a sales rep for team numbers, and changes period via the URL', async () => {
    useAuthStore.getState().setUser(testUser({ role: 'sales_rep' }))
    renderWithProviders(<ReportsPage />)
    await screen.findByText('Won revenue', { selector: 'p' })
    expect(requested().some((u) => u.pathname.endsWith('rep-performance'))).toBe(false)

    await userEvent.selectOptions(screen.getByLabelText('Period'), '30d')
    await vi.waitFor(() =>
      expect(requested().some((u) => u.searchParams.get('start') === periodStart('30d'))).toBe(true),
    )
  })

  it('every chart has a table view', async () => {
    useAuthStore.getState().setUser(testUser())
    renderWithProviders(<ReportsPage />)
    const views = await screen.findByRole('group', { name: 'Forecast by expected close month view' })
    await userEvent.click(within(views).getByRole('button', { name: 'table' }))
    expect(screen.getByText('Overdue')).toBeInTheDocument()
    expect(screen.getByText('$3,900')).toBeInTheDocument()
  })
})

describe('periodStart', () => {
  const now = new Date('2026-12-11T15:00:00Z')
  it('counts days inclusively and snaps months and years', () => {
    expect(periodStart('30d', now)).toBe('2026-11-12')
    expect(periodStart('90d', now)).toBe('2026-09-13')
    expect(periodStart('12m', now)).toBe('2026-01-01')
    expect(periodStart('ytd', now)).toBe('2026-01-01')
  })
})
