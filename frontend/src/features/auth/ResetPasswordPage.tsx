import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Link, useSearchParams } from 'react-router'
import { z } from 'zod'

import { errorMessage } from '@/api/errors'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Form'

import { useResetPassword } from './api'
import { AuthLayout } from './AuthLayout'

const schema = z
  .object({
    password: z.string().min(12, 'Use at least 12 characters').max(128),
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, { path: ['confirm'], message: "Passwords don't match" })
type Values = z.infer<typeof schema>

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const reset = useResetPassword()
  const { register, handleSubmit, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema),
  })
  const onSubmit = handleSubmit(({ password }) => reset.mutate({ token, password }))

  return (
    <AuthLayout title="Choose a new password">
      {!token ? (
        <p role="alert" className="text-sm text-red-700">
          This reset link is incomplete.{' '}
          <Link className="font-medium text-brand-600" to="/forgot-password">Ask for a new one</Link>.
        </p>
      ) : reset.isSuccess ? (
        <div role="status" className="space-y-4 text-sm text-slate-700">
          <p>Your password has been changed, and you've been signed out everywhere else.</p>
          <Link className="block w-full rounded-md bg-brand-600 px-4 py-2 text-center font-medium text-white"
            to="/login">Sign in</Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          {reset.isError && (
            <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
              {errorMessage(reset.error)}.{' '}
              <Link className="font-medium underline" to="/forgot-password">Get a new link</Link>
            </p>
          )}
          <Field label="New password" error={errors.password?.message} hint="At least 12 characters">
            {(id, d) => (
              <Input id={id} type="password" autoComplete="new-password" aria-describedby={d}
                aria-invalid={!!errors.password} {...register('password')} />
            )}
          </Field>
          <Field label="Repeat new password" error={errors.confirm?.message}>
            {(id, d) => (
              <Input id={id} type="password" autoComplete="new-password" aria-describedby={d}
                aria-invalid={!!errors.confirm} {...register('confirm')} />
            )}
          </Field>
          <Button type="submit" className="w-full" loading={reset.isPending}>
            Set new password
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
