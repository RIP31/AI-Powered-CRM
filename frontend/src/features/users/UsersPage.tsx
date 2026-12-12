import { Copy, Plus, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { errorMessage } from '@/api/errors'
import { type InvitationCreated, ROLES, type Role } from '@/api/types'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Field, Input, Select } from '@/components/ui/Form'
import { Modal } from '@/components/ui/Modal'
import { PageHeader } from '@/components/ui/PageHeader'
import { ErrorState, Spinner } from '@/components/ui/States'
import { Table, Td, Th } from '@/components/ui/Table'
import { formatDate, humanize } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useAuthStore } from '@/stores/auth'

import { useCreateTeam, useInvitations, useInvite, useTeams, useUpdateUser, useUsers } from './api'

function InviteModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const invite = useInvite()
  const teams = useTeams()
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<Role>('sales_rep')
  const [teamId, setTeamId] = useState('')
  const [created, setCreated] = useState<InvitationCreated | null>(null)
  const link = created ? `${window.location.origin}/accept-invitation?token=${encodeURIComponent(created.token)}` : ''
  const close = () => { setCreated(null); setEmail(''); onClose() }

  return (
    <Modal
      open={open}
      onClose={close}
      title={created ? 'Invitation sent' : 'Invite a teammate'}
      footer={created ? <Button onClick={close}>Done</Button> : (
        <>
          <Button variant="secondary" onClick={close}>Cancel</Button>
          <Button
            loading={invite.isPending}
            disabled={!email}
            onClick={() => invite.mutate(
              { email, role, team_id: teamId || null },
              { onSuccess: setCreated, onError: (e) => toast.error(errorMessage(e)) },
            )}
          >
            Send invitation
          </Button>
        </>
      )}
    >
      {created ? (
        <div className="space-y-3 text-sm">
          <p>We've emailed an invitation to <strong>{created.email}</strong>. If it doesn't arrive, send them this link. It works once and expires {formatDate(created.expires_at)}.</p>
          <div className="flex gap-2">
            <Input readOnly value={link} aria-label="Invitation link" onFocus={(e) => e.target.select()} />
            <Button variant="secondary" aria-label="Copy link"
              onClick={() => navigator.clipboard.writeText(link).then(() => toast.success('Link copied'))}>
              <Copy className="size-4" />
            </Button>
          </div>
          <p className="text-xs text-slate-500">This link won't be shown again.</p>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Email" className="sm:col-span-2">
            {(id) => <Input id={id} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />}
          </Field>
          <Field label="Role">
            {(id) => (
              <Select id={id} value={role} onChange={(e) => setRole(e.target.value as Role)}>
                {ROLES.map((r) => <option key={r} value={r}>{humanize(r)}</option>)}
              </Select>
            )}
          </Field>
          <Field label="Team">
            {(id) => (
              <Select id={id} value={teamId} onChange={(e) => setTeamId(e.target.value)}>
                <option value="">No team</option>
                {teams.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </Select>
            )}
          </Field>
        </div>
      )}
    </Modal>
  )
}

function NewTeamModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const users = useUsers()
  const create = useCreateTeam()
  const [name, setName] = useState('')
  const [managerId, setManagerId] = useState('')
  const managers = users.data?.filter((u) => u.role === 'manager') ?? []
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="New team"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button
            disabled={!name.trim()}
            loading={create.isPending}
            onClick={() => create.mutate(
              { name: name.trim(), manager_id: managerId || null },
              { onSuccess: () => { toast.success('Team created'); setName(''); onClose() },
                onError: (e) => toast.error(errorMessage(e)) },
            )}
          >
            Create team
          </Button>
        </>
      }
    >
      <div className="grid gap-4">
        <Field label="Team name">{(id) => <Input id={id} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <Field label="Manager" hint="Only users with the Manager role can lead a team">
          {(id, d) => (
            <Select id={id} aria-describedby={d} value={managerId} onChange={(e) => setManagerId(e.target.value)}>
              <option value="">No manager yet</option>
              {managers.map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}
            </Select>
          )}
        </Field>
      </div>
    </Modal>
  )
}

export function UsersPage() {
  const me = useAuthStore((s) => s.user)
  const isAdmin = can.manageUsers(me?.role)
  const users = useUsers()
  const teams = useTeams()
  const invitations = useInvitations(isAdmin)
  const update = useUpdateUser()
  const [modal, setModal] = useState<'invite' | 'team' | null>(null)
  const teamName = (id: string | null) => teams.data?.find((t) => t.id === id)?.name ?? '—'

  const change = (id: string, body: Parameters<typeof update.mutate>[0]['body'], message: string) =>
    update.mutate({ id, body }, {
      onSuccess: () => toast.success(message),
      onError: (e) => toast.error(errorMessage(e)),
    })

  return (
    <>
      <PageHeader
        title="Users & teams"
        subtitle={isAdmin ? 'Everyone in your organization' : 'Your team'}
        actions={isAdmin && (
          <>
            <Button variant="secondary" onClick={() => setModal('team')}><Plus className="size-4" />New team</Button>
            <Button onClick={() => setModal('invite')}><UserPlus className="size-4" />Invite</Button>
          </>
        )}
      />
      <Card className="mb-6">
        {users.isLoading && <Spinner />}
        {users.error && <ErrorState error={users.error} />}
        {users.data && (
          <Table>
            <thead><tr><Th>Name</Th><Th>Email</Th><Th>Role</Th><Th>Team</Th><Th>Status</Th></tr></thead>
            <tbody>
              {users.data.map((u) => {
                const self = u.id === me?.id
                return (
                  <tr key={u.id}>
                    <Td className="font-medium">{u.full_name}{self && <span className="text-slate-400"> (you)</span>}</Td>
                    <Td>{u.email}</Td>
                    <Td>
                      {isAdmin && !self ? (
                        <Select aria-label={`Role for ${u.full_name}`} className="w-36" value={u.role}
                          onChange={(e) => change(u.id, { role: e.target.value as Role }, 'Role updated')}>
                          {ROLES.map((r) => <option key={r} value={r}>{humanize(r)}</option>)}
                        </Select>
                      ) : humanize(u.role)}
                    </Td>
                    <Td>
                      {isAdmin ? (
                        <Select aria-label={`Team for ${u.full_name}`} className="w-36" value={u.team_id ?? ''}
                          onChange={(e) => change(u.id, { team_id: e.target.value || null }, 'Team updated')}>
                          <option value="">No team</option>
                          {teams.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                        </Select>
                      ) : teamName(u.team_id)}
                    </Td>
                    <Td>
                      {isAdmin && !self ? (
                        <Button size="sm" variant="ghost"
                          onClick={() => change(u.id, { is_active: !u.is_active }, u.is_active ? 'User deactivated' : 'User reactivated')}>
                          {u.is_active ? <Badge tone="green">Active</Badge> : <Badge tone="gray">Inactive</Badge>}
                        </Button>
                      ) : u.is_active ? <Badge tone="green">Active</Badge> : <Badge tone="gray">Inactive</Badge>}
                    </Td>
                  </tr>
                )
              })}
            </tbody>
          </Table>
        )}
      </Card>
      {isAdmin && (
        <Card>
          <CardHeader title="Pending invitations" />
          {invitations.data?.length === 0 && <p className="px-4 py-6 text-sm text-slate-500">No pending invitations.</p>}
          <ul className="divide-y divide-slate-100">
            {invitations.data?.map((i) => (
              <li key={i.id} className="flex justify-between px-4 py-2.5 text-sm">
                <span>{i.email} · {humanize(i.role)}</span>
                <span className="text-slate-500">expires {formatDate(i.expires_at)}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <InviteModal open={modal === 'invite'} onClose={() => setModal(null)} />
      <NewTeamModal open={modal === 'team'} onClose={() => setModal(null)} />
    </>
  )
}
