import { useState } from 'react'
import { toast } from 'sonner'

import { errorMessage } from '@/api/errors'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { DetailList } from '@/components/ui/DetailList'
import { Field, Input } from '@/components/ui/Form'
import { PageHeader } from '@/components/ui/PageHeader'
import { useUpdateUser } from '@/features/users/api'
import { formatDate, humanize } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

import { ChangePasswordCard, EmailPreferencesCard } from './SecurityCards'

export function SettingsPage() {
  const me = useAuthStore((s) => s.user)
  const update = useUpdateUser()
  const [name, setName] = useState(me?.full_name ?? '')
  if (!me) return null

  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid max-w-3xl gap-6">
        <Card>
          <CardHeader title="Profile" />
          <form
            className="flex items-end gap-3 p-4"
            onSubmit={(e) => {
              e.preventDefault()
              update.mutate({ id: me.id, body: { full_name: name.trim() } }, {
                onSuccess: () => toast.success('Profile updated'),
                onError: (err) => toast.error(errorMessage(err)),
              })
            }}
          >
            <Field label="Full name" className="flex-1">
              {(id) => <Input id={id} value={name} onChange={(e) => setName(e.target.value)} />}
            </Field>
            <Button type="submit" loading={update.isPending} disabled={!name.trim() || name === me.full_name}>Save</Button>
          </form>
        </Card>
        <ChangePasswordCard />
        <EmailPreferencesCard me={me} />
        <Card>
          <CardHeader title="Account" />
          <DetailList items={[
            ['Email', me.email],
            ['Role', humanize(me.role)],
            ['Member since', formatDate(me.created_at)],
          ]} />
        </Card>
      </div>
    </>
  )
}
