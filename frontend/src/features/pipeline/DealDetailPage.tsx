import { Mail, Pencil, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'

import { api, unwrap } from '@/api/client'
import { errorMessage } from '@/api/errors'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { DetailList } from '@/components/ui/DetailList'
import { DealStatusBadge } from '@/components/ui/Labels'
import { PageHeader } from '@/components/ui/PageHeader'
import { ErrorState, Spinner } from '@/components/ui/States'
import { useAccount } from '@/features/accounts/api'
import { Timeline } from '@/features/activities/Timeline'
import { useContact } from '@/features/contacts/api'
import { DraftEmailModal } from '@/features/ai/DraftEmailModal'
import { useUserName } from '@/features/users/api'
import { cn } from '@/lib/cn'
import { formatDate, formatDateTime, formatMoney, fullName } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth'
import { useQueryClient } from '@tanstack/react-query'

import { useDeal, useMoveStage, usePipelines, useStageHistory } from './api'
import { DealFormModal } from './DealFormModal'
import { LostReasonModal } from './LostReasonModal'

export function DealDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const role = useAuthStore((s) => s.user?.role)
  const { data: deal, isLoading, error } = useDeal(id)
  const pipelines = usePipelines()
  const history = useStageHistory(id)
  const account = useAccount(deal?.account_id ?? undefined)
  const contact = useContact(deal?.contact_id ?? undefined)
  const move = useMoveStage()
  const userName = useUserName()
  const [editing, setEditing] = useState(false)
  const [drafting, setDrafting] = useState(false)
  const [losing, setLosing] = useState<string | null>(null)

  if (isLoading) return <Spinner />
  if (error || !deal) return <ErrorState error={error ?? new Error('Deal not found')} />
  const pipeline = pipelines.data?.find((p) => p.id === deal.pipeline_id)
  const stageName = (sid: string | null) => pipeline?.stages.find((s) => s.id === sid)?.name ?? '—'

  const moveTo = (stageId: string, lostReason?: string) =>
    move.mutate(
      { id: deal.id, body: { stage_id: stageId, lost_reason: lostReason ?? null } },
      {
        onSuccess: () => {
          setLosing(null)
          qc.invalidateQueries({ queryKey: ['deals', deal.id] })
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )

  return (
    <>
      <PageHeader
        title={<span className="flex items-center gap-3">{deal.name} <DealStatusBadge status={deal.status} /></span>}
        subtitle={`${formatMoney(deal.amount, deal.currency)} · ${pipeline?.name ?? ''} pipeline`}
        actions={
          <>
            <Button variant="secondary" onClick={() => setDrafting(true)}><Mail className="size-4" />Draft email</Button>
            <Button variant="secondary" onClick={() => setEditing(true)}><Pencil className="size-4" />Edit</Button>
            {can.deleteRecords(role) && (
              <Button
                variant="secondary"
                onClick={async () => {
                  if (!window.confirm('Delete this deal?')) return
                  try {
                    unwrap(await api.DELETE('/api/v1/deals/{deal_id}', { params: { path: { deal_id: deal.id } } }))
                    qc.invalidateQueries({ queryKey: ['deals'] })
                    qc.invalidateQueries({ queryKey: ['board'] })
                    toast.success('Deal deleted')
                    navigate('/pipeline')
                  } catch (e) {
                    toast.error(errorMessage(e))
                  }
                }}
              >
                <Trash2 className="size-4" />Delete
              </Button>
            )}
          </>
        }
      />

      {pipeline && (
        <Card className="mb-6 p-4">
          <p className="mb-3 text-sm font-medium text-slate-700">Stage</p>
          <div className="flex flex-wrap gap-2" role="group" aria-label="Move to stage">
            {pipeline.stages.map((s) => {
              const current = s.id === deal.stage_id
              return (
                <button
                  key={s.id}
                  type="button"
                  disabled={current || move.isPending}
                  aria-pressed={current}
                  onClick={() => (s.is_lost ? setLosing(s.id) : moveTo(s.id))}
                  className={cn(
                    'rounded-full border px-3 py-1 text-sm',
                    current
                      ? 'border-brand-600 bg-brand-600 text-white'
                      : 'border-slate-300 bg-white text-slate-700 hover:border-brand-500',
                    s.is_won && !current && 'hover:border-emerald-500',
                    s.is_lost && !current && 'hover:border-red-500',
                  )}
                >
                  {s.name}
                </button>
              )
            })}
          </div>
          {deal.status === 'lost' && deal.lost_reason && (
            <p className="mt-3 text-sm text-red-700">Lost: {deal.lost_reason}</p>
          )}
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6">
          <Card>
            <CardHeader title="Details" />
            <DetailList items={[
              ['Account', deal.account_id && <Link className="text-brand-700 hover:underline" to={`/accounts/${deal.account_id}`}>{account.data?.name ?? 'View'}</Link>],
              ['Contact', deal.contact_id && contact.data && <Link className="text-brand-700 hover:underline" to={`/contacts/${deal.contact_id}`}>{fullName(contact.data)}</Link>],
              ['Expected close', formatDate(deal.expected_close_date)],
              ['Closed', deal.closed_at && formatDateTime(deal.closed_at)],
              ['Owner', userName(deal.owner_id)],
            ]} />
          </Card>
          <Card>
            <CardHeader title="Stage history" />
            <ol className="divide-y divide-slate-100">
              {history.data?.map((h) => (
                <li key={h.id} className="px-4 py-2.5 text-sm">
                  <p>
                    {h.from_stage_id ? <>{stageName(h.from_stage_id)} → </> : 'Created in '}
                    <strong>{stageName(h.to_stage_id)}</strong>
                  </p>
                  <p className="text-xs text-slate-500">{userName(h.changed_by_id)} · {formatDateTime(h.changed_at)}</p>
                </li>
              ))}
            </ol>
          </Card>
        </div>
        <div className="lg:col-span-2">
          <Timeline parent="deals" parentId={deal.id} />
        </div>
      </div>
      {drafting && (
        <DraftEmailModal open onClose={() => setDrafting(false)} entityType="deal" entityId={deal.id} recipientEmail={null} />
      )}
      <DealFormModal open={editing} onClose={() => setEditing(false)} deal={deal} pipeline={pipeline} />
      <LostReasonModal open={!!losing} loading={move.isPending} onCancel={() => setLosing(null)}
        onConfirm={(reason) => losing && moveTo(losing, reason)} />
    </>
  )
}
