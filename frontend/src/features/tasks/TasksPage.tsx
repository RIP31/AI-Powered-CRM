import { Check, Plus, RotateCcw } from 'lucide-react'
import { useMemo, useState } from 'react'
import { toast } from 'sonner'

import { errorMessage } from '@/api/errors'
import type { Task } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PriorityBadge, TaskStatusBadge } from '@/components/ui/Labels'
import { PageHeader } from '@/components/ui/PageHeader'
import { Pagination } from '@/components/ui/Pagination'
import { EmptyState, ErrorState, Spinner } from '@/components/ui/States'
import { useUserName } from '@/features/users/api'
import { cn } from '@/lib/cn'
import { formatDateTime } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

import { type TaskQuery, useCompleteTask, useSaveTask, useTasks } from './api'
import { TaskFormModal } from './TaskFormModal'

type View = 'mine' | 'today' | 'overdue' | 'team' | 'completed'
const LIMIT = 25

function todayRange(): { due_after: string; due_before: string } {
  // "Today" in the user's own timezone, which the server doesn't know.
  const start = new Date()
  start.setHours(0, 0, 0, 0)
  const end = new Date(start)
  end.setDate(end.getDate() + 1)
  return { due_after: start.toISOString(), due_before: end.toISOString() }
}

export function TasksPage() {
  const me = useAuthStore((s) => s.user)
  const [view, setView] = useState<View>('mine')
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState<Task | 'new' | null>(null)
  const complete = useCompleteTask()
  const reopen = useSaveTask()
  const userName = useUserName()

  const query = useMemo<TaskQuery>(() => {
    const base = { limit: LIMIT, offset }
    switch (view) {
      case 'mine': return { ...base, assignee_id: me?.id, status: 'open' }
      case 'today': return { ...base, assignee_id: me?.id, status: 'open', ...todayRange() }
      case 'overdue': return { ...base, overdue: true }
      case 'team': return { ...base, status: 'open' }
      case 'completed': return { ...base, status: 'completed', sort: '-created_at' }
    }
  }, [view, offset, me?.id])
  const { data, isLoading, error, refetch } = useTasks(query)
  const views: [View, string][] = [
    ['mine', 'My open tasks'], ['today', 'Due today'], ['overdue', 'Overdue'],
    ...(me?.role !== 'sales_rep' ? [['team', 'Team'] as [View, string]] : []),
    ['completed', 'Completed'],
  ]

  return (
    <>
      <PageHeader
        title="Tasks"
        subtitle="Follow-ups and to-dos"
        actions={<Button onClick={() => setEditing('new')}><Plus className="size-4" />New task</Button>}
      />
      <div className="mb-4 flex flex-wrap gap-2" role="tablist">
        {views.map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={view === key}
            onClick={() => { setView(key); setOffset(0) }}
            className={cn(
              'rounded-full px-3 py-1.5 text-sm font-medium',
              view === key ? 'bg-brand-600 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50',
            )}
          >
            {label}
          </button>
        ))}
      </div>
      <Card>
        {isLoading && <Spinner />}
        {error && <ErrorState error={error} onRetry={() => refetch()} />}
        {data && data.items.length === 0 && <EmptyState title="Nothing here. Nice work." />}
        <ul className="divide-y divide-slate-100">
          {data?.items.map((t) => {
            const overdue = t.status === 'open' && t.due_at && new Date(t.due_at) < new Date()
            return (
              <li key={t.id} className="flex items-start gap-3 px-4 py-3">
                {t.status === 'open' ? (
                  <button
                    type="button"
                    aria-label={`Complete ${t.title}`}
                    onClick={() => complete.mutate(t.id, {
                      onSuccess: () => toast.success('Task completed'),
                      onError: (e) => toast.error(errorMessage(e)),
                    })}
                    className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded border border-slate-300 hover:border-brand-500 hover:bg-brand-50"
                  >
                    <Check className="size-3 text-transparent hover:text-brand-600" />
                  </button>
                ) : (
                  <button
                    type="button"
                    aria-label={`Reopen ${t.title}`}
                    onClick={() => reopen.mutate({ id: t.id, body: { status: 'open' } })}
                    className="mt-0.5 text-slate-400 hover:text-slate-600"
                  >
                    <RotateCcw className="size-4" />
                  </button>
                )}
                <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setEditing(t)}>
                  <p className={cn('text-sm font-medium', t.status === 'completed' && 'text-slate-400 line-through')}>
                    {t.title}
                  </p>
                  <p className={cn('text-xs', overdue ? 'font-medium text-red-600' : 'text-slate-500')}>
                    {t.due_at ? `Due ${formatDateTime(t.due_at)}` : 'No due date'}
                    {t.assignee_id !== me?.id && ` · ${userName(t.assignee_id)}`}
                  </p>
                </button>
                <div className="flex shrink-0 items-center gap-2">
                  <PriorityBadge priority={t.priority} />
                  {t.status !== 'open' && <TaskStatusBadge status={t.status} />}
                </div>
              </li>
            )
          })}
        </ul>
        {data && <Pagination total={data.total} limit={LIMIT} offset={offset} onChange={setOffset} />}
      </Card>
      <TaskFormModal
        open={editing !== null}
        onClose={() => setEditing(null)}
        task={editing && editing !== 'new' ? editing : undefined}
      />
    </>
  )
}
