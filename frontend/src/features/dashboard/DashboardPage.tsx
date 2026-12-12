import { useQuery } from '@tanstack/react-query'
import { AlertCircle, CheckSquare, DollarSign, Target } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { api, unwrap } from '@/api/client'
import { Card, CardHeader } from '@/components/ui/Card'
import { PriorityBadge } from '@/components/ui/Labels'
import { EmptyState, Spinner } from '@/components/ui/States'
import { useBoard, usePipelines } from '@/features/pipeline/api'
import { useTasks } from '@/features/tasks/api'
import { formatDateTime, formatMoney, fullName } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

function Stat({ label, value, icon, to }: { label: string; value: ReactNode; icon: ReactNode; to: string }) {
  return (
    <Link to={to}>
      <Card className="flex items-center gap-4 p-4 transition-shadow hover:shadow-md">
        <div className="flex size-10 items-center justify-center rounded-lg bg-brand-50 text-brand-600">{icon}</div>
        <div>
          <p className="text-sm text-slate-500">{label}</p>
          <p className="text-xl font-semibold">{value ?? '—'}</p>
        </div>
      </Card>
    </Link>
  )
}

export function DashboardPage() {
  const me = useAuthStore((s) => s.user)
  const openLeads = useQuery({
    queryKey: ['leads', 'dashboard'],
    queryFn: async () => unwrap(await api.GET('/api/v1/leads', {
      params: { query: { status: 'new', limit: 5, sort: '-created_at' } },
    })),
  })
  const pipelines = usePipelines()
  const board = useBoard(pipelines.data?.find((p) => p.is_default)?.id)
  const myTasks = useTasks({ assignee_id: me?.id, status: 'open', limit: 5 })
  const overdue = useTasks({ overdue: true, limit: 1 })

  const open = board.data?.columns.filter((c) => !c.stage.is_won && !c.stage.is_lost) ?? []
  const weighted = open.reduce((s, c) => s + Number(c.weighted_amount), 0)
  const openCount = open.reduce((s, c) => s + c.deal_count, 0)

  return (
    <>
      <h1 className="mb-1 text-xl font-semibold">Good to see you, {me?.full_name.split(' ')[0]}</h1>
      <p className="mb-6 text-sm text-slate-500">Here's where things stand.</p>
      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="New leads" value={openLeads.data?.total} icon={<Target className="size-5" />} to="/leads" />
        <Stat label="Open deals" value={board.data ? openCount : undefined} icon={<DollarSign className="size-5" />} to="/pipeline" />
        <Stat label="Weighted pipeline" value={board.data ? formatMoney(weighted) : undefined} icon={<DollarSign className="size-5" />} to="/pipeline" />
        <Stat label="Overdue tasks" value={overdue.data?.total} icon={<AlertCircle className="size-5" />} to="/tasks" />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="My open tasks" action={<Link to="/tasks" className="text-sm text-brand-600">View all</Link>} />
          {myTasks.isLoading && <Spinner />}
          {myTasks.data?.items.length === 0 && <EmptyState title="No open tasks." />}
          <ul className="divide-y divide-slate-100">
            {myTasks.data?.items.map((t) => (
              <li key={t.id} className="flex items-center justify-between gap-3 px-4 py-2.5">
                <div className="flex min-w-0 items-center gap-2">
                  <CheckSquare className="size-4 shrink-0 text-slate-400" aria-hidden />
                  <span className="truncate text-sm">{t.title}</span>
                </div>
                <span className="flex shrink-0 items-center gap-2 text-xs text-slate-500">
                  {t.due_at && formatDateTime(t.due_at)}<PriorityBadge priority={t.priority} />
                </span>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <CardHeader title="Newest leads" action={<Link to="/leads" className="text-sm text-brand-600">View all</Link>} />
          {openLeads.isLoading && <Spinner />}
          {openLeads.data?.items.length === 0 && <EmptyState title="No new leads." />}
          <ul className="divide-y divide-slate-100">
            {openLeads.data?.items.map((l) => (
              <li key={l.id} className="flex items-center justify-between px-4 py-2.5 text-sm">
                <Link to={`/leads/${l.id}`} className="font-medium text-brand-700 hover:underline">{fullName(l)}</Link>
                <span className="text-slate-500">{l.company_name ?? ''}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
      <p className="mt-6 text-sm text-slate-500">
        Revenue, forecast, funnel and team numbers are on the{' '}
        <Link to="/reports" className="text-brand-600 hover:underline">Reports</Link> page.
      </p>
    </>
  )
}
