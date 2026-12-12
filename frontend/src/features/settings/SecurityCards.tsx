import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'

import { errorMessage } from '@/api/errors'
import type { User } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Field, Input } from '@/components/ui/Form'
import { useChangePassword } from '@/features/auth/api'
import { useUpdateUser } from '@/features/users/api'

const schema = z
  .object({
    current_password: z.string().min(1, 'Enter your current password'),
    new_password: z.string().min(12, 'Use at least 12 characters').max(128),
    confirm: z.string(),
  })
  .refine((v) => v.new_password === v.confirm, { path: ['confirm'], message: "Passwords don't match" })
  .refine((v) => v.new_password !== v.current_password, {
    path: ['new_password'],
    message: 'Choose a password that is different from your current one',
  })
type Values = z.infer<typeof schema>

export function ChangePasswordCard() {
  const change = useChangePassword()
  const { register, handleSubmit, reset, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema),
  })
  const onSubmit = handleSubmit(({ current_password, new_password }) =>
    change.mutate({ current_password, new_password }, {
      onSuccess: () => {
        reset()
        toast.success('Password changed. Your other sessions were signed out.')
      },
    }),
  )

  return (
    <Card>
      <CardHeader title="Password" />
      <form onSubmit={onSubmit} className="grid gap-4 p-4 sm:grid-cols-3" noValidate>
        {change.isError && (
          <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700 sm:col-span-3">
            {errorMessage(change.error)}
          </p>
        )}
        <Field label="Current password" error={errors.current_password?.message}>
          {(id, d) => (
            <Input id={id} type="password" autoComplete="current-password" aria-describedby={d}
              aria-invalid={!!errors.current_password} {...register('current_password')} />
          )}
        </Field>
        <Field label="New password" error={errors.new_password?.message} hint="At least 12 characters">
          {(id, d) => (
            <Input id={id} type="password" autoComplete="new-password" aria-describedby={d}
              aria-invalid={!!errors.new_password} {...register('new_password')} />
          )}
        </Field>
        <Field label="Repeat new password" error={errors.confirm?.message}>
          {(id, d) => (
            <Input id={id} type="password" autoComplete="new-password" aria-describedby={d}
              aria-invalid={!!errors.confirm} {...register('confirm')} />
          )}
        </Field>
        <div className="sm:col-span-3">
          <Button type="submit" loading={change.isPending}>Change password</Button>
        </div>
      </form>
    </Card>
  )
}

export function EmailPreferencesCard({ me }: { me: User }) {
  const update = useUpdateUser()
  const toggle = (checked: boolean) =>
    update.mutate({ id: me.id, body: { email_task_reminders: checked } }, {
      onSuccess: () => toast.success(checked ? 'Reminder emails on' : 'Reminder emails off'),
      onError: (err) => toast.error(errorMessage(err)),
    })

  return (
    <Card>
      <CardHeader title="Email notifications" />
      <label className="flex items-start gap-3 p-4 text-sm">
        <input
          type="checkbox"
          className="mt-0.5 size-4 rounded border-slate-300 text-brand-600"
          checked={me.email_task_reminders}
          disabled={update.isPending}
          onChange={(e) => toggle(e.target.checked)}
        />
        <span>
          <span className="block font-medium text-slate-800">Email me task reminders</span>
          <span className="text-slate-500">
            When a task's reminder time comes, send an email to {me.email}. You always get the
            in-app notification.
          </span>
        </span>
      </label>
    </Card>
  )
}
