import { AlertTriangle, ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react'
import type { ReactNode } from 'react'
import { useSearchParams } from 'react-router'

import type { ReportSummary, SummaryFigures } from '@/api/types'
import { Card, CardHeader } from '@/components/ui/Card'
import { Select } from '@/components/ui/Form'
import { PageHeader } from '@/components/ui/PageHeader'
import { ErrorState, Spinner } from '@/components/ui/States'
import { Table, Td, Th } from '@/components/ui/Table'
import { formatMoney, humanize } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth'

import {
  PERIODS,
  periodStart,
  useForecast,
  useFunnel,
  useLeadSources,
  useRepPerformance,
  useRevenue,
  useSummary,
  type PeriodKey,
} from './api'
import { ForecastChart, FunnelChart, FunnelTable, RevenueChart } from './charts'
import { pct } from './viz'

type Kpi = {
  label: string
  value: (f: SummaryFigures) => number | null
  format: (v: number) => string
  /** For metrics where a smaller number is better (sales cycle length). */
  lowerIsBetter?: boolean
}

const KPIS: Kpi[] = [
  { label: 'Won revenue', value: (f) => f.won_revenue, format: (v) => formatMoney(v) },
  { label: 'Deals won', value: (f) => f.won_deals, format: String },
  { label: 'Win rate', value: (f) => f.win_rate, format: (v) => pct(v) },
  { label: 'Average deal size', value: (f) => f.avg_deal_size, format: (v) => formatMoney(v) },
  { label: 'Sales cycle', value: (f) => f.avg_sales_cycle_days, format: (v) => `${Math.round(v)} days`, lowerIsBetter: true },
  { label: 'New leads', value: (f) => f.new_leads, format: String },
  { label: 'Lead conversion', value: (f) => f.lead_conversion_rate, format: (v) => pct(v) },
]

function Delta({ current, previous, lowerIsBetter }: { current: number | null; previous: number | null; lowerIsBetter?: boolean }) {
  if (current === null || previous === null || previous === 0) {
    return <span className="text-xs text-slate-400">No earlier figure to compare</span>
  }
  const change = (current - previous) / Math.abs(previous)
  if (Math.abs(change) < 0.005) {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-slate-500">
        <Minus className="size-3.5" aria-hidden /> Same as previous period
      </span>
    )
  }
  const up = change > 0
  const good = up !== !!lowerIsBetter
  const Icon = up ? ArrowUpRight : ArrowDownRight
  return (
    <span className={`inline-flex items-center gap-1 text-xs ${good ? 'text-emerald-700' : 'text-red-700'}`}>
      <Icon className="size-3.5" aria-hidden />
      {up ? '+' : '−'}{Math.abs(Math.round(change * 100))}% vs previous period
    </span>
  )
}

function KpiTile({ label, value, footer }: { label: string; value: ReactNode; footer?: ReactNode }) {
  return (
    <Card className="p-4">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900">{value}</p>
      {footer && <div className="mt-1">{footer}</div>}
    </Card>
  )
}

function SummaryTiles({ summary }: { summary: ReportSummary }) {
  return (
    <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {KPIS.map((k) => {
        const current = k.value(summary.current)
        return (
          <KpiTile
            key={k.label}
            label={k.label}
            value={current === null ? '—' : k.format(current)}
            footer={<Delta current={current} previous={k.value(summary.previous)} lowerIsBetter={k.lowerIsBetter} />}
          />
        )
      })}
      <KpiTile
        label="Open pipeline"
        value={formatMoney(summary.open_pipeline)}
        footer={
          <span className="text-xs text-slate-500">
            {summary.open_deals} open deals · {formatMoney(summary.weighted_pipeline)} weighted
          </span>
        }
      />
    </div>
  )
}

export function ReportsPage() {
  const role = useAuthStore((s) => s.user?.role)
  const [params, setParams] = useSearchParams()
  const period = (PERIODS.find((p) => p.key === params.get('period'))?.key ?? '90d') as PeriodKey
  const start = periodStart(period)
  const teamView = can.viewTeamReports(role)

  const summary = useSummary(start)
  const revenue = useRevenue(start)
  const funnel = useFunnel(start)
  const sources = useLeadSources(start)
  const reps = useRepPerformance(start, teamView)
  const forecast = useForecast(6)

  const scope = role === 'admin' ? 'Everyone in your organization' : role === 'manager' ? 'You and your team' : 'Your own records'

  return (
    <>
      <PageHeader
        title="Reports"
        subtitle={`${scope} · dates in UTC`}
        actions={
          <label className="flex items-center gap-2 text-sm text-slate-600">
            Period
            <Select
              aria-label="Period"
              value={period}
              onChange={(e) => setParams((p) => { p.set('period', e.target.value); return p }, { replace: true })}
            >
              {PERIODS.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
            </Select>
          </label>
        }
      />

      {summary.data && summary.data.currencies.length > 1 && (
        <div role="alert" className="mb-4 flex items-center gap-2 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          <AlertTriangle className="size-4 shrink-0" aria-hidden />
          Deals use more than one currency ({summary.data.currencies.join(', ')}). Totals add them up without conversion.
        </div>
      )}

      {summary.isLoading && <Spinner label="Loading reports" />}
      {summary.error && <ErrorState error={summary.error} onRetry={() => summary.refetch()} />}
      {summary.data && <SummaryTiles summary={summary.data} />}

      <section className="mb-6">
        {forecast.error && <ErrorState error={forecast.error} onRetry={() => forecast.refetch()} />}
        {forecast.data && (
          <>
            <ForecastChart buckets={forecast.data.buckets} threshold={forecast.data.commit_threshold} />
            <p className="mt-2 text-xs text-slate-500">
              Forecast covers all open deals from today ({forecast.data.as_of}) and ignores the period filter.
              Weighted total {formatMoney(forecast.data.total_weighted)}, committed{' '}
              {formatMoney(forecast.data.total_committed)}, best case {formatMoney(forecast.data.total_pipeline)}.
            </p>
          </>
        )}
      </section>

      <div className="mb-6 grid gap-6 lg:grid-cols-2">
        {revenue.data && <RevenueChart report={revenue.data} />}
        {funnel.data && <FunnelChart report={funnel.data} />}
      </div>

      {funnel.data && funnel.data.deals > 0 && (
        <Card className="mb-6">
          <CardHeader title="Are the stage probabilities realistic?" />
          <p className="px-4 pt-3 text-xs text-slate-500">
            The forecast trusts each stage's configured win chance. "Actual win rate" is how often
            closed deals that reached the stage were won. A big gap means the forecast is off.
          </p>
          <FunnelTable report={funnel.data} />
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Leads by source" />
          {sources.data && sources.data.sources.length === 0 && (
            <p className="px-4 py-8 text-center text-sm text-slate-500">No leads created in this period.</p>
          )}
          {sources.data && sources.data.sources.length > 0 && (
            <Table>
              <thead>
                <tr>
                  <Th>Source</Th><Th className="text-right">Leads</Th><Th className="text-right">Converted</Th>
                  <Th className="text-right">Rate</Th><Th className="text-right">Won revenue</Th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {sources.data.sources.map((s) => (
                  <tr key={s.source}>
                    <Td>{humanize(s.source)}</Td>
                    <Td className="text-right">{s.leads}</Td>
                    <Td className="text-right">{s.converted}</Td>
                    <Td className="text-right">{pct(s.conversion_rate)}</Td>
                    <Td className="text-right">{formatMoney(s.won_revenue)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>

        {teamView && (
          <Card>
            <CardHeader title={role === 'admin' ? 'Rep leaderboard' : 'Team leaderboard'} />
            {reps.data && (
              <Table>
                <thead>
                  <tr>
                    <Th>Person</Th><Th className="text-right">Won</Th><Th className="text-right">Win rate</Th>
                    <Th className="text-right">Weighted pipeline</Th><Th className="text-right">Activities</Th>
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {reps.data.reps.map((r) => (
                    <tr key={r.user_id}>
                      <Td>{r.full_name}</Td>
                      <Td className="text-right">{formatMoney(r.won_revenue)} <span className="text-slate-400">({r.won_deals})</span></Td>
                      <Td className="text-right">{pct(r.win_rate)}</Td>
                      <Td className="text-right">{formatMoney(r.weighted_pipeline)}</Td>
                      <Td className="text-right">{r.activities}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </Card>
        )}
      </div>
    </>
  )
}
