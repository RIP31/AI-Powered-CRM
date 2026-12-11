import { ArrowRightLeft, Mail, Pencil, Trash2, UserCheck } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'

import { errorMessage } from '@/api/errors'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { DetailList } from '@/components/ui/DetailList'
import { Field } from '@/components/ui/Form'
import { LeadStatusBadge, PriorityBadge } from '@/components/ui/Labels'
import { Modal } from '@/components/ui/Modal'
import { PageHeader } from '@/components/ui/PageHeader'
import { ErrorState, Spinner } from '@/components/ui/States'
import { Timeline } from '@/features/activities/Timeline'
import { DraftEmailModal } from '@/features/ai/DraftEmailModal'
import { ScoreCard } from '@/features/scoring/ScoreCard'
import { useUserName } from '@/features/users/api'
import { OwnerSelect } from '@/features/users/OwnerSelect'
import { formatDateTime, formatMoney, fullName, humanize } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth'

import { useAssignLead, useDeleteLead, useLead } from './api'
import { ConvertLeadModal } from './ConvertLeadModal'
import { LeadFormModal } from './LeadFormModal'

export function LeadDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const role = useAuthStore((s) => s.user?.role)
  const { data: lead, isLoading, error } = useLead(id)
  const [modal, setModal] = useState<'edit' | 'convert' | 'assign' | 'email' | null>(null)
  const [assignee, setAssignee] = useState('')
  const assign = useAssignLead()
  const remove = useDeleteLead()
  const userName = useUserName()

  if (isLoading) return <Spinner />
  if (error || !lead) return <ErrorState error={error ?? new Error('Lead not found')} />
  const converted = lead.status === 'converted'

  return (
    <>
      <PageHeader
        title={<span className="flex items-center gap-3">{fullName(lead)} <LeadStatusBadge status={lead.status} /></span>}
        subtitle={[lead.job_title, lead.company_name].filter(Boolean).join(' at ') || undefined}
        actions={
          !converted && (
            <>
              {lead.status !== 'unqualified' && (
                <Button onClick={() => setModal('convert')}><ArrowRightLeft className="size-4" />Convert</Button>
              )}
              <Button variant="secondary" onClick={() => setModal('email')}><Mail className="size-4" />Draft email</Button>
              <Button variant="secondary" onClick={() => setModal('edit')}><Pencil className="size-4" />Edit</Button>
              {can.reassign(role) && (
                <Button variant="secondary" onClick={() => { setAssignee(lead.owner_id); setModal('assign') }}>
                  <UserCheck className="size-4" />Assign
                </Button>
              )}
              {can.deleteRecords(role) && (
                <Button
                  variant="secondary"
                  onClick={() => {
                    if (!window.confirm('Delete this lead?')) return
                    remove.mutate(lead.id, {
                      onSuccess: () => { toast.success('Lead deleted'); navigate('/leads') },
                      onError: (e) => toast.error(errorMessage(e)),
                    })
                  }}
                >
                  <Trash2 className="size-4" />Delete
                </Button>
              )}
            </>
          )
        }
      />
      {converted && (
        <div className="mb-6 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Converted {formatDateTime(lead.converted_at)}.{' '}
          {lead.converted_contact_id && <Link className="font-medium underline" to={`/contacts/${lead.converted_contact_id}`}>Contact</Link>}
          {lead.converted_account_id && <> · <Link className="font-medium underline" to={`/accounts/${lead.converted_account_id}`}>Account</Link></>}
          {lead.converted_deal_id && <> · <Link className="font-medium underline" to={`/deals/${lead.converted_deal_id}`}>Deal</Link></>}
        </div>
      )}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6">
        <ScoreCard lead={lead} />
        <Card className="self-start">
          <CardHeader title="Details" />
          <DetailList items={[
            ['Email', lead.email],
            ['Phone', lead.phone],
            ['Source', humanize(lead.source)],
            ['Priority', <PriorityBadge key="p" priority={lead.priority} />],
            ['Estimated value', formatMoney(lead.estimated_value)],
            ['Owner', userName(lead.owner_id)],
            ['Notes', lead.notes],
          ]} />
        </Card>
        </div>
        <div className="lg:col-span-2">
          <Timeline parent="leads" parentId={lead.id} canLog={!converted} />
        </div>
      </div>
      <LeadFormModal open={modal === 'edit'} onClose={() => setModal(null)} lead={lead} />
      {modal === 'email' && (
        <DraftEmailModal open onClose={() => setModal(null)} entityType="lead" entityId={lead.id} recipientEmail={lead.email} />
      )}
      {modal === 'convert' && <ConvertLeadModal open lead={lead} onClose={() => setModal(null)} />}
      <Modal
        open={modal === 'assign'}
        onClose={() => setModal(null)}
        title="Assign lead"
        footer={
          <>
            <Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button>
            <Button
              loading={assign.isPending}
              onClick={() =>
                assign.mutate({ id: lead.id, ownerId: assignee }, {
                  onSuccess: () => { toast.success('Lead assigned'); setModal(null) },
                  onError: (e) => toast.error(errorMessage(e)),
                })
              }
            >
              Assign
            </Button>
          </>
        }
      >
        <Field label="New owner">
          {(fid) => <OwnerSelect id={fid} value={assignee} onChange={(e) => setAssignee(e.target.value)} />}
        </Field>
      </Modal>
    </>
  )
}
