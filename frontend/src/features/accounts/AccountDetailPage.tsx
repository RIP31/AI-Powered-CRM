import { Pencil, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'

import { errorMessage } from '@/api/errors'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { DetailList } from '@/components/ui/DetailList'
import { DealStatusBadge } from '@/components/ui/Labels'
import { PageHeader } from '@/components/ui/PageHeader'
import { EmptyState, ErrorState, Spinner } from '@/components/ui/States'
import { Timeline } from '@/features/activities/Timeline'
import { useContacts } from '@/features/contacts/api'
import { useDeals } from '@/features/pipeline/api'
import { useUserName } from '@/features/users/api'
import { formatMoney, fullName } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth'

import { useAccount, useDeleteAccount } from './api'
import { AccountFormModal } from './AccountFormModal'

export function AccountDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const role = useAuthStore((s) => s.user?.role)
  const [editing, setEditing] = useState(false)
  const { data: account, isLoading, error } = useAccount(id)
  const contacts = useContacts({ account_id: id, limit: 50 }, !!id)
  const deals = useDeals({ account_id: id, limit: 50 }, !!id)
  const remove = useDeleteAccount()
  const userName = useUserName()

  if (isLoading) return <Spinner />
  if (error || !account) return <ErrorState error={error ?? new Error('Account not found')} />

  return (
    <>
      <PageHeader
        title={account.name}
        subtitle={account.industry ?? undefined}
        actions={
          <>
            <Button variant="secondary" onClick={() => setEditing(true)}><Pencil className="size-4" />Edit</Button>
            {can.deleteRecords(role) && (
              <Button
                variant="secondary"
                loading={remove.isPending}
                onClick={() => {
                  if (!window.confirm(`Delete ${account.name}?`)) return
                  remove.mutate(account.id, {
                    onSuccess: () => { toast.success('Account deleted'); navigate('/accounts') },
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
        <div className="space-y-6">
          <Card>
            <CardHeader title="Details" />
            <DetailList items={[
              ['Owner', userName(account.owner_id)],
              ['Website', account.website],
              ['Phone', account.phone],
              ['Employees', account.employee_count?.toLocaleString()],
              ['Annual revenue', formatMoney(account.annual_revenue)],
              ['Location', [account.city, account.country].filter(Boolean).join(', ') || null],
              ['Notes', account.notes],
            ]} />
          </Card>
          <Card>
            <CardHeader title={`Contacts (${contacts.data?.total ?? 0})`} />
            {contacts.data?.items.length === 0 && <EmptyState title="No contacts at this account." />}
            <ul className="divide-y divide-slate-100">
              {contacts.data?.items.map((c) => (
                <li key={c.id} className="px-4 py-2.5 text-sm">
                  <Link to={`/contacts/${c.id}`} className="font-medium text-brand-700 hover:underline">{fullName(c)}</Link>
                  {c.job_title && <span className="text-slate-500"> · {c.job_title}</span>}
                </li>
              ))}
            </ul>
          </Card>
          <Card>
            <CardHeader title={`Deals (${deals.data?.total ?? 0})`} />
            {deals.data?.items.length === 0 && <EmptyState title="No deals yet." />}
            <ul className="divide-y divide-slate-100">
              {deals.data?.items.map((d) => (
                <li key={d.id} className="flex items-center justify-between px-4 py-2.5 text-sm">
                  <Link to={`/deals/${d.id}`} className="font-medium text-brand-700 hover:underline">{d.name}</Link>
                  <span className="flex items-center gap-2">{formatMoney(d.amount, d.currency)}<DealStatusBadge status={d.status} /></span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
        <div className="lg:col-span-2">
          <Timeline parent="accounts" parentId={account.id} />
        </div>
      </div>
      <AccountFormModal open={editing} onClose={() => setEditing(false)} account={account} />
    </>
  )
}
