import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Link, useNavigate } from 'react-router'
import { z } from 'zod'

import { errorMessage } from '@/api/errors'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Form'

import { useRegister } from './api'
import { AuthLayout } from './AuthLayout'

const schema = z.object({
  organization_name: z.string().trim().min(1, 'Enter your company name').max(200),
  full_name: z.string().trim().min(1, 'Enter your name').max(200),
  email: z.email('Enter a valid email'),
  password: z.string().min(12, 'Use at least 12 characters').max(128),
})
type Values = z.infer<typeof schema>

export function RegisterPage() {
  const navigate = useNavigate()
  const registerOrg = useRegister()
  const { register, handleSubmit, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema),
  })
  const onSubmit = handleSubmit((values) =>
    registerOrg.mutate(values, { onSuccess: () => navigate('/', { replace: true }) }),
  )

  return (
    <AuthLayout
      title="Create your organization"
      footer={
        <>
          Already have an account? <Link className="font-medium text-brand-600" to="/login">Sign in</Link>
        </>
      }
    >
      <p className="mb-4 text-sm text-slate-600">
        You'll be the Admin. Invite your team from Users once you're in.
      </p>
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {registerOrg.isError && (
          <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
            {errorMessage(registerOrg.error)}
          </p>
        )}
        <Field label="Company name" error={errors.organization_name?.message}>
          {(id, d) => <Input id={id} aria-describedby={d} {...register('organization_name')} />}
        </Field>
        <Field label="Your name" error={errors.full_name?.message}>
          {(id, d) => (
            <Input id={id} autoComplete="name" aria-describedby={d} {...register('full_name')} />
          )}
        </Field>
        <Field label="Work email" error={errors.email?.message}>
          {(id, d) => (
            <Input id={id} type="email" autoComplete="email" aria-describedby={d}
              {...register('email')} />
          )}
        </Field>
        <Field label="Password" error={errors.password?.message} hint="At least 12 characters">
          {(id, d) => (
            <Input id={id} type="password" autoComplete="new-password" aria-describedby={d}
              {...register('password')} />
          )}
        </Field>
        <Button type="submit" className="w-full" loading={registerOrg.isPending}>
          Create organization
        </Button>
      </form>
    </AuthLayout>
  )
}
