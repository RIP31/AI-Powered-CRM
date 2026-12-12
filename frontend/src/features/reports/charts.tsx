import { useState, type ReactNode } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from 'recharts'

import type { ForecastBucket, FunnelReport, RevenueReport } from '@/api/types'
import { Card } from '@/components/ui/Card'
import { Table, Td, Th } from '@/components/ui/Table'
import { cn } from '@/lib/cn'
import { formatMoney } from '@/lib/format'

import { VIZ, pct } from './viz'

const compact = new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 })
const axisMoney = (v: number) => (Math.abs(v) >= 10_000 ? `$${compact.format(v)}` : formatMoney(v))

const axisProps = {
  tick: { fill: VIZ.muted, fontSize: 12 },
  tickLine: false,
  axisLine: { stroke: VIZ.axis },
} as const

export function ChartCard({
  title,
  subtitle,
  chart,
  table,
  className,
}: {
  title: string
  subtitle?: ReactNode
  chart: ReactNode
  table: ReactNode
  className?: string
}) {
  const [view, setView] = useState<'chart' | 'table'>('chart')
  return (
    <Card className={cn('flex flex-col', className)}>
      <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
          {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
        </div>
        <div className="flex shrink-0 rounded-md border border-slate-200 p-0.5 text-xs" role="group" aria-label={`${title} view`}>
          {(['chart', 'table'] as const).map((v) => (
            <button
              key={v}
              type="button"
              aria-pressed={view === v}
              onClick={() => setView(v)}
              className={cn(
                'rounded px-2 py-1 capitalize',
                view === v ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100',
              )}
            >
              {v}
            </button>
          ))}
        </div>
      </div>
      <div className="flex-1 p-4">{view === 'chart' ? chart : table}</div>
    </Card>
  )
}

function TooltipBox({ title, rows }: { title: ReactNode; rows: { label: string; value: string; color?: string }[] }) {
  return (
    <div className="rounded-md border border-slate-200 bg-white px-3 py-2 text-xs shadow-md">
      <p className="mb-1 font-medium text-slate-900">{title}</p>
      {rows.map((r) => (
        <p key={r.label} className="flex items-center gap-2 text-slate-600">
          {r.color && <span className="size-2 rounded-full" style={{ background: r.color }} aria-hidden />}
          <span>{r.label}</span>
          <span className="ml-auto pl-3 font-medium text-slate-900 tabular-nums">{r.value}</span>
        </p>
      ))}
    </div>
  )
}

const monthLabel = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString(undefined, { month: 'short', year: '2-digit', timeZone: 'UTC' })

// --- Revenue ---------------------------------------------------------------------------

export function RevenueChart({ report }: { report: RevenueReport }) {
  const data = report.months.map((m) => ({ ...m, label: monthLabel(m.month) }))
  const empty = data.every((m) => m.won_deals === 0 && m.lost_deals === 0)
  return (
    <ChartCard
      title="Won revenue by month"
      subtitle="Deals closed won, by close month (UTC)"
      chart={
        empty ? (
          <p className="py-16 text-center text-sm text-slate-500">No deals closed in this period.</p>
        ) : (
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={data} margin={{ top: 8, right: 8, left: 8, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke={VIZ.grid} />
              <XAxis dataKey="label" {...axisProps} interval="preserveStartEnd" minTickGap={8} />
              <YAxis {...axisProps} axisLine={false} tickFormatter={axisMoney} width={64} />
              <Tooltip
                cursor={{ fill: '#f1f5f9' }}
                content={({ active, payload }: TooltipContentProps) => {
                  const row = active ? payload?.[0]?.payload : undefined
                  if (!row) return null
                  return (
                    <TooltipBox
                      title={monthLabel(row.month)}
                      rows={[
                        { label: 'Won revenue', value: formatMoney(row.won_revenue), color: VIZ.series[0] },
                        { label: 'Deals won', value: String(row.won_deals) },
                        { label: 'Deals lost', value: String(row.lost_deals) },
                      ]}
                    />
                  )
                }}
              />
              <Bar dataKey="won_revenue" name="Won revenue" fill={VIZ.series[0]} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        )
      }
      table={
        <Table>
          <thead>
            <tr><Th>Month</Th><Th className="text-right">Won revenue</Th><Th className="text-right">Won</Th><Th className="text-right">Lost</Th></tr>
          </thead>
          <tbody className="tabular-nums">
            {data.map((m) => (
              <tr key={m.month}>
                <Td>{m.label}</Td>
                <Td className="text-right">{formatMoney(m.won_revenue)}</Td>
                <Td className="text-right">{m.won_deals}</Td>
                <Td className="text-right">{m.lost_deals}</Td>
              </tr>
            ))}
          </tbody>
        </Table>
      }
    />
  )
}

// --- Forecast --------------------------------------------------------------------------

const FORECAST_SERIES = [
  { key: 'committed', label: 'Committed', color: VIZ.series[0] },
  { key: 'weighted', label: 'Weighted', color: VIZ.series[1] },
  { key: 'pipeline', label: 'Best case', color: VIZ.series[2] },
] as const

export function ForecastChart({ buckets, threshold }: { buckets: ForecastBucket[]; threshold: number }) {
  // Empty "later" / "no date" buckets are noise on the chart; the table keeps every row.
  const data = buckets.filter((b) => b.deals > 0 || b.month !== null)
  return (
    <ChartCard
      title="Forecast by expected close month"
      subtitle={`Committed = deals at ${Math.round(threshold * 100)}%+ stages · Weighted = amount × stage probability · Best case = everything open`}
      chart={
        <ResponsiveContainer width="100%" height={280}>
          <BarChart data={data} barGap={2} barCategoryGap="20%" margin={{ top: 8, right: 8, left: 8, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke={VIZ.grid} />
            <XAxis dataKey="label" {...axisProps} interval={0} />
            <YAxis {...axisProps} axisLine={false} tickFormatter={axisMoney} width={64} />
            <Legend
              verticalAlign="top"
              align="right"
              height={28}
              iconType="circle"
              iconSize={8}
              itemSorter={null}
              formatter={(value) => <span className="text-xs text-slate-600">{value}</span>}
            />
            <Tooltip
              cursor={{ fill: '#f1f5f9' }}
              content={({ active, payload }: TooltipContentProps) => {
                const row = (active ? payload?.[0]?.payload : undefined) as ForecastBucket | undefined
                if (!row) return null
                return (
                  <TooltipBox
                    title={`${row.label} · ${row.deals} deal${row.deals === 1 ? '' : 's'}`}
                    rows={[
                      ...FORECAST_SERIES.map((s) => ({ label: s.label, value: formatMoney(row[s.key]), color: s.color })),
                      ...(row.won > 0 ? [{ label: 'Already won', value: formatMoney(row.won) }] : []),
                    ]}
                  />
                )
              }}
            />
            {FORECAST_SERIES.map((s) => (
              <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      }
      table={
        <Table>
          <thead>
            <tr>
              <Th>Close</Th><Th className="text-right">Deals</Th>
              {FORECAST_SERIES.map((s) => <Th key={s.key} className="text-right">{s.label}</Th>)}
              <Th className="text-right">Already won</Th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {buckets.map((b) => (
              <tr key={b.key}>
                <Td>{b.label}</Td>
                <Td className="text-right">{b.deals}</Td>
                {FORECAST_SERIES.map((s) => <Td key={s.key} className="text-right">{formatMoney(b[s.key])}</Td>)}
                <Td className="text-right">{formatMoney(b.won)}</Td>
              </tr>
            ))}
          </tbody>
        </Table>
      }
    />
  )
}

// --- Funnel ----------------------------------------------------------------------------

export function FunnelChart({ report }: { report: FunnelReport }) {
  const data = report.stages
  return (
    <ChartCard
      title="Pipeline funnel"
      subtitle={`${report.deals} deals created in this period · ${report.won} won · ${report.lost} lost`}
      chart={
        report.deals === 0 ? (
          <p className="py-16 text-center text-sm text-slate-500">No deals were created in this period.</p>
        ) : (
          <ResponsiveContainer width="100%" height={Math.max(160, data.length * 44)}>
            <BarChart data={data} layout="vertical" margin={{ top: 0, right: 40, left: 8, bottom: 0 }}>
              <CartesianGrid horizontal={false} stroke={VIZ.grid} />
              <XAxis type="number" {...axisProps} allowDecimals={false} />
              <YAxis type="category" dataKey="name" {...axisProps} width={96} />
              <Tooltip
                cursor={{ fill: '#f1f5f9' }}
                content={({ active, payload }: TooltipContentProps) => {
                  const row = (active ? payload?.[0]?.payload : undefined) as FunnelReport['stages'][number] | undefined
                  if (!row) return null
                  return (
                    <TooltipBox
                      title={row.name}
                      rows={[
                        { label: 'Deals reached', value: String(row.reached), color: VIZ.series[0] },
                        { label: 'Configured win chance', value: pct(row.configured_probability) },
                        { label: 'Actual win rate', value: pct(row.historical_win_rate) },
                      ]}
                    />
                  )
                }}
              />
              <Bar dataKey="reached" name="Deals reached" fill={VIZ.series[0]} radius={[0, 4, 4, 0]} maxBarSize={24} isAnimationActive={false}>
                <LabelList dataKey="reached" position="right" fill={VIZ.ink} fontSize={12} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        )
      }
      table={<FunnelTable report={report} />}
    />
  )
}

export function FunnelTable({ report }: { report: FunnelReport }) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>Stage</Th><Th className="text-right">Reached</Th><Th className="text-right">Closed since</Th>
          <Th className="text-right">Configured</Th><Th className="text-right">Actual win rate</Th>
        </tr>
      </thead>
      <tbody className="tabular-nums">
        {report.stages.map((s) => (
          <tr key={s.stage_id}>
            <Td>{s.name}</Td>
            <Td className="text-right">{s.reached}</Td>
            <Td className="text-right">{s.closed_after_reaching}</Td>
            <Td className="text-right">{pct(s.configured_probability)}</Td>
            <Td className="text-right">{pct(s.historical_win_rate)}</Td>
          </tr>
        ))}
      </tbody>
    </Table>
  )
}
