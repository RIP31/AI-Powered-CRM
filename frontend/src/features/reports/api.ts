import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'

export type PeriodKey = '30d' | '90d' | '12m' | 'ytd'

export const PERIODS: { key: PeriodKey; label: string }[] = [
  { key: '30d', label: 'Last 30 days' },
  { key: '90d', label: 'Last 90 days' },
  { key: '12m', label: 'Last 12 months' },
  { key: 'ytd', label: 'Year to date' },
]

const isoDate = (d: Date) => d.toISOString().slice(0, 10)

/** Start date (UTC, inclusive) for a preset; the server defaults the end to today. */
export function periodStart(key: PeriodKey, now = new Date()): string {
  const today = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()))
  if (key === 'ytd') return isoDate(new Date(Date.UTC(today.getUTCFullYear(), 0, 1)))
  if (key === '12m') return isoDate(new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth() - 11, 1)))
  const days = key === '30d' ? 30 : 90
  return isoDate(new Date(today.getTime() - (days - 1) * 86_400_000))
}

// Keep the previous period's numbers on screen while the next ones load (no skeleton flash).
const report = { placeholderData: keepPreviousData, staleTime: 60_000 }

export function useSummary(start: string) {
  return useQuery({
    queryKey: ['reports', 'summary', start],
    queryFn: async () => unwrap(await api.GET('/api/v1/reports/summary', { params: { query: { start } } })),
    ...report,
  })
}

export function useRevenue(start: string) {
  return useQuery({
    queryKey: ['reports', 'revenue', start],
    queryFn: async () => unwrap(await api.GET('/api/v1/reports/revenue', { params: { query: { start } } })),
    ...report,
  })
}

export function useFunnel(start: string) {
  return useQuery({
    queryKey: ['reports', 'funnel', start],
    queryFn: async () => unwrap(await api.GET('/api/v1/reports/funnel', { params: { query: { start } } })),
    ...report,
  })
}

export function useLeadSources(start: string) {
  return useQuery({
    queryKey: ['reports', 'sources', start],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/reports/leads-by-source', { params: { query: { start } } })),
    ...report,
  })
}

export function useRepPerformance(start: string, enabled: boolean) {
  return useQuery({
    queryKey: ['reports', 'reps', start],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/reports/rep-performance', { params: { query: { start } } })),
    enabled,
    ...report,
  })
}

export function useForecast(months = 6) {
  return useQuery({
    queryKey: ['reports', 'forecast', months],
    queryFn: async () => unwrap(await api.GET('/api/v1/reports/forecast', { params: { query: { months } } })),
    ...report,
  })
}
