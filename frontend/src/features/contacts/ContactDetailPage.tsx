import { Mail, Pencil, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'

import { errorMessage } from '@/api/errors'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { DetailList } from '@/components/ui/DetailList'
import { PageHeader } from '@/components/ui/PageHeader'
import { ErrorState, Spinner } from '@/components/ui/States'
import { useAccount } from '@/features/accounts/api'
import { Timeline } from '@/features/activities/Timeline'
import { DraftEmailModal } from '@/features/ai/DraftEmailModal'
import { useUserName } from '@/features/users/api'
import { fullName } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth'

import { useContact, useDeleteContact } from './api'
import { ContactFormModal } from './ContactFormModal'

export function ContactDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const role = useAuthStore((s) => s.user?.role)
  const [editing, setEditing] = useState(false)
  const [drafting, setDrafting] = useState(false)
  const { data: contact, isLoading, error } = useContact(id)
  const account = useAccount(contact?.account_id ?? undefined)
  const remove = useDeleteContact()
  const userName = useUserName()

  if (isLoading) return <Spinner />
  if (error || !contact) return <ErrorState error={error ?? new Error('Contact not found')} />

  return (
    <>
      <PageHeader
        title={fullName(contact)}
        subtitle={[contact.job_title, account.data?.name].filter(Boolean).join(' at ') || undefined}
        actions={
          <>
            <Button variant="secondary" onClick={() => setDrafting(true)}><Mail className="size-4" />Draft email</Button>
            <Button variant="secondary" onClick={() => setEditing(true)}><Pencil className="size-4" />Edit</Button>
            {can.deleteRecords(role) && (
              <Button
                variant="secondary"
                onClick={() => {
                  if (!window.confirm(`Delete ${fullName(contact)}?`)) return
                  remove.mutate(contact.id, {
                    onSuccess: () => { toast.success('Contact deleted'); navigate('/contacts') },
                    onError: (e) => toast.error(errorMessage(e)),
                  })
                }}
              >
                <Trash2 className="size-4" />Delete
              </Button>
            )}
          </>
        }
      />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="self-start">
          <CardHeader title="Details" />
          <DetailList items={[
            ['Email', contact.email && <a className="text-brand-700 hover:underline" href={`mailto:${contact.email}`}>{contact.email}</a>],
            ['Phone', contact.phone],
            ['Account', contact.account_id && <Link className="text-brand-700 hover:underline" to={`/accounts/${contact.account_id}`}>{account.data?.name ?? 'View account'}</Link>],
            ['Owner', userName(contact.owner_id)],
          ]} />
        </Card>
        <div className="lg:col-span-2">
          <Timeline parent="contacts" parentId={contact.id} />
        </div>
      </div>
      {drafting && (
        <DraftEmailModal open onClose={() => setDrafting(false)} entityType="contact" entityId={contact.id} recipientEmail={contact.email} />
      )}
      <ContactFormModal open={editing} onClose={() => setEditing(false)} contact={contact} />
    </>
  )
}
