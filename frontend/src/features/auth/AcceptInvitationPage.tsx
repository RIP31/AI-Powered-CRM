import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useNavigate, useSearchParams } from 'react-router'
import { z } from 'zod'

import { errorMessage } from '@/api/errors'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Form'

import { useAcceptInvitation } from './api'
import { AuthLayout } from './AuthLayout'

const schema = z.object({
  full_name: z.string().trim().min(1, 'Enter your name').max(200),
  password: z.string().min(12, 'Use at least 12 characters').max(128),
})
type Values = z.infer<typeof schema>

export function AcceptInvitationPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const navigate = useNavigate()
  const accept = useAcceptInvitation()
  const { register, handleSubmit, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema),
  })
  const onSubmit = handleSubmit((values) =>
    accept.mutate({ ...values, token }, { onSuccess: () => navigate('/', { replace: true }) }),
  )

  return (
    <AuthLayout title="Join your team">
      {!token ? (
        <p role="alert" className="text-sm text-red-700">
          This invitation link is incomplete. Ask your admin for a new one.
        </p>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          {accept.isError && (
            <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
              {errorMessage(accept.error)}
            </p>
          )}
          <Field label="Your name" error={errors.full_name?.message}>
            {(id, d) => <Input id={id} aria-describedby={d} {...register('full_name')} />}
          </Field>
          <Field label="Choose a password" error={errors.password?.message}
            hint="At least 12 characters">
            {(id, d) => (
              <Input id={id} type="password" autoComplete="new-password" aria-describedby={d}
                {...register('password')} />
            )}
          </Field>
          <Button type="submit" className="w-full" loading={accept.isPending}>
            Join
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
