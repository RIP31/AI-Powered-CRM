import { zodResolver } from '@hookform/resolvers/zod'
import { Calendar, Mail, MessageSquare, Phone } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'

import { errorMessage } from '@/api/errors'
import { ACTIVITY_TYPES, type ActivityType } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Field, Input, Select, Textarea } from '@/components/ui/Form'
import { EmptyState, ErrorState, Spinner } from '@/components/ui/States'
import { useUserName } from '@/features/users/api'
import { formatDateTime, humanize } from '@/lib/format'

import { type TimelineParent, useLogActivity, useTimeline } from './api'

const ICONS: Record<ActivityType, typeof Phone> = {
  call: Phone,
  email: Mail,
  meeting: Calendar,
  note: MessageSquare,
}

const PARENT_FIELD = {
  leads: 'lead_id',
  contacts: 'contact_id',
  accounts: 'account_id',
  deals: 'deal_id',
} as const

const schema = z.object({
  type: z.enum(['call', 'email', 'meeting', 'note']),
  subject: z.string().trim().min(1, 'Add a short subject').max(200),
  body: z.string().max(20_000).optional(),
})
type Values = z.infer<typeof schema>

function LogActivityForm({ parent, parentId }: { parent: TimelineParent; parentId: string }) {
  const log = useLogActivity()
  const { register, handleSubmit, reset, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { type: 'call', subject: '', body: '' },
  })
  const onSubmit = handleSubmit((values) =>
    log.mutate(
      { ...values, body: values.body || null, [PARENT_FIELD[parent]]: parentId },
      {
        onSuccess: () => {
          reset({ type: values.type, subject: '', body: '' })
          toast.success('Activity logged')
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    ),
  )
  return (
    <form onSubmit={onSubmit} className="space-y-3 border-b border-slate-200 p-4" noValidate>
      <div className="grid gap-3 sm:grid-cols-[8rem_1fr]">
        <Field label="Type">
          {(id) => (
            <Select id={id} {...register('type')}>
              {ACTIVITY_TYPES.map((t) => <option key={t} value={t}>{humanize(t)}</option>)}
            </Select>
          )}
        </Field>
        <Field label="Subject" error={errors.subject?.message}>
          {(id, d) => <Input id={id} aria-describedby={d} placeholder="e.g. Discovery call" {...register('subject')} />}
        </Field>
      </div>
      <Field label="Notes">
        {(id) => <Textarea id={id} rows={2} {...register('body')} />}
      </Field>
      <div className="flex justify-end">
        <Button type="submit" size="sm" loading={log.isPending}>Log activity</Button>
      </div>
    </form>
  )
}

export function Timeline({ parent, parentId, canLog = true }: {
  parent: TimelineParent
  parentId: string
  canLog?: boolean
}) {
  const { data, isLoading, error, refetch } = useTimeline(parent, parentId)
  const userName = useUserName()
  return (
    <Card>
      <CardHeader title="Activity" />
      {canLog && <LogActivityForm parent={parent} parentId={parentId} />}
      {isLoading && <Spinner />}
      {error && <ErrorState error={error} onRetry={() => refetch()} />}
      {data && data.items.length === 0 && <EmptyState title="No activity yet." />}
      <ol className="divide-y divide-slate-100">
        {data?.items.map((a) => {
          const Icon = ICONS[a.type]
          return (
            <li key={a.id} className="flex gap-3 px-4 py-3">
              <div className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full bg-slate-100">
                <Icon className="size-4 text-slate-600" aria-hidden />
              </div>
              <div className="min-w-0">
                <p className="text-sm font-medium">{a.subject}</p>
                {a.body && <p className="mt-0.5 text-sm whitespace-pre-line text-slate-600">{a.body}</p>}
                <p className="mt-1 text-xs text-slate-400">
                  {humanize(a.type)} · {userName(a.owner_id)} · {formatDateTime(a.occurred_at)}
                </p>
              </div>
            </li>
          )
        })}
      </ol>
    </Card>
  )
}
