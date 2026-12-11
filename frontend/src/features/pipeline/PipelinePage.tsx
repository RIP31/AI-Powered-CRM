import {
  DndContext,
  type DragEndEvent,
  KeyboardSensor,
  PointerSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
} from '@dnd-kit/core'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { errorMessage } from '@/api/errors'
import type { BoardColumnT, Deal } from './types'
import { Button } from '@/components/ui/Button'
import { Select } from '@/components/ui/Form'
import { PageHeader } from '@/components/ui/PageHeader'
import { ErrorState, Spinner } from '@/components/ui/States'
import { useUserName, useUsers } from '@/features/users/api'
import { cn } from '@/lib/cn'
import { formatDate, formatMoney } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth'

import { useBoard, useMoveStage, usePipelines } from './api'
import { DealFormModal } from './DealFormModal'
import { LostReasonModal } from './LostReasonModal'

function DealCard({ deal, ownerName }: { deal: Deal; ownerName: string }) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({ id: deal.id })
  const style = transform ? { transform: `translate3d(${transform.x}px, ${transform.y}px, 0)` } : undefined
  return (
    <div
      ref={setNodeRef}
      style={style}
      {...listeners}
      {...attributes}
      aria-roledescription="Draggable deal"
      className={cn(
        'cursor-grab rounded-md border border-slate-200 bg-white p-3 shadow-xs focus-visible:outline-2 focus-visible:outline-brand-500',
        isDragging && 'z-10 cursor-grabbing opacity-80 shadow-lg',
      )}
    >
      <Link to={`/deals/${deal.id}`} className="text-sm font-medium text-slate-900 hover:underline"
        onPointerDown={(e) => e.stopPropagation()}>
        {deal.name}
      </Link>
      <p className="mt-1 text-sm font-semibold text-slate-700">{formatMoney(deal.amount, deal.currency)}</p>
      <p className="mt-1 text-xs text-slate-500">
        {ownerName}{deal.expected_close_date && ` · closes ${formatDate(deal.expected_close_date)}`}
      </p>
    </div>
  )
}

function Column({ column, ownerName }: { column: BoardColumnT; ownerName: (id: string) => string }) {
  const { setNodeRef, isOver } = useDroppable({ id: column.stage.id })
  const { stage } = column
  return (
    <section
      ref={setNodeRef}
      aria-label={stage.name}
      data-stage-id={stage.id}
      className={cn(
        'flex w-72 shrink-0 flex-col rounded-lg bg-slate-100 transition-colors',
        isOver && 'bg-brand-100 ring-2 ring-brand-500',
      )}
    >
      <header className="px-3 pt-3 pb-2">
        <div className="flex items-center justify-between">
          <h2 className={cn('text-sm font-semibold', stage.is_won && 'text-emerald-700', stage.is_lost && 'text-red-700')}>
            {stage.name}
          </h2>
          <span className="text-xs text-slate-500">{column.deal_count}</span>
        </div>
        <p className="text-xs text-slate-500">
          {formatMoney(column.total_amount)}
          {!stage.is_won && !stage.is_lost && <> · weighted {formatMoney(column.weighted_amount)}</>}
        </p>
      </header>
      <div className="flex min-h-24 flex-1 flex-col gap-2 px-3 pb-3">
        {column.deals.map((d) => <DealCard key={d.id} deal={d} ownerName={ownerName(d.owner_id)} />)}
        {column.deal_count > column.deals.length && (
          <p className="text-center text-xs text-slate-500">+{column.deal_count - column.deals.length} more</p>
        )}
      </div>
    </section>
  )
}

export function PipelinePage() {
  const role = useAuthStore((s) => s.user?.role)
  const pipelines = usePipelines()
  const [pipelineId, setPipelineId] = useState<string>()
  const [ownerId, setOwnerId] = useState('')
  const [creating, setCreating] = useState(false)
  const [pendingLoss, setPendingLoss] = useState<{ dealId: string; stageId: string } | null>(null)
  const users = useUsers()
  const userName = useUserName()

  const pipeline = pipelines.data?.find((p) => p.id === pipelineId) ?? pipelines.data?.find((p) => p.is_default)
  const boardKey = ['board', pipeline?.id, ownerId || null]
  const board = useBoard(pipeline?.id, ownerId || undefined)
  const move = useMoveStage(boardKey)
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor),
  )

  const doMove = (dealId: string, stageId: string, lostReason?: string) =>
    move.mutate(
      { id: dealId, body: { stage_id: stageId, lost_reason: lostReason ?? null } },
      { onError: (e) => toast.error(errorMessage(e)), onSuccess: () => setPendingLoss(null) },
    )

  const onDragEnd = ({ active, over }: DragEndEvent) => {
    if (!over || !board.data) return
    const dealId = String(active.id)
    const stageId = String(over.id)
    const deal = board.data.columns.flatMap((c) => c.deals).find((d) => d.id === dealId)
    if (!deal || deal.stage_id === stageId) return
    const stage = board.data.columns.find((c) => c.stage.id === stageId)?.stage
    if (stage?.is_lost) setPendingLoss({ dealId, stageId })
    else doMove(dealId, stageId)
  }

  const openColumns = board.data?.columns.filter((c) => !c.stage.is_won && !c.stage.is_lost) ?? []
  const openTotal = openColumns.reduce((sum, c) => sum + Number(c.total_amount), 0)
  const weightedTotal = openColumns.reduce((sum, c) => sum + Number(c.weighted_amount), 0)

  return (
    <>
      <PageHeader
        title="Pipeline"
        subtitle={board.data && `Open: ${formatMoney(openTotal)} · Weighted forecast: ${formatMoney(weightedTotal)}`}
        actions={
          <>
            {(pipelines.data?.length ?? 0) > 1 && (
              <Select aria-label="Pipeline" className="w-auto" value={pipeline?.id} onChange={(e) => setPipelineId(e.target.value)}>
                {pipelines.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </Select>
            )}
            {can.reassign(role) && (
              <Select aria-label="Owner" className="w-auto" value={ownerId} onChange={(e) => setOwnerId(e.target.value)}>
                <option value="">Everyone</option>
                {users.data?.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
              </Select>
            )}
            <Button onClick={() => setCreating(true)} disabled={!pipeline}><Plus className="size-4" />New deal</Button>
          </>
        }
      />
      {(pipelines.isLoading || board.isLoading) && <Spinner />}
      {(pipelines.error || board.error) && <ErrorState error={pipelines.error ?? board.error} onRetry={() => board.refetch()} />}
      {board.data && (
        <DndContext sensors={sensors} onDragEnd={onDragEnd}>
          <div className="-mx-4 flex gap-4 overflow-x-auto px-4 pb-4 lg:-mx-8 lg:px-8">
            {board.data.columns.map((c) => <Column key={c.stage.id} column={c} ownerName={userName} />)}
          </div>
        </DndContext>
      )}
      <p className="mt-2 text-xs text-slate-500">
        Drag a deal to move it. With a keyboard, focus a deal, press Space, use the arrow keys, then Space again.
      </p>
      <DealFormModal open={creating} onClose={() => setCreating(false)} pipeline={pipeline} />
      <LostReasonModal
        open={!!pendingLoss}
        loading={move.isPending}
        onCancel={() => setPendingLoss(null)}
        onConfirm={(reason) => pendingLoss && doMove(pendingLoss.dealId, pendingLoss.stageId, reason)}
      />
    </>
  )
}
