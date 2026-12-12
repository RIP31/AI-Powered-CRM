import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Link, useLocation, useNavigate } from 'react-router'
import { z } from 'zod'

import { errorMessage } from '@/api/errors'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Form'

import { useLogin } from './api'
import { AuthLayout } from './AuthLayout'

const schema = z.object({
  email: z.email('Enter a valid email'),
  password: z.string().min(1, 'Enter your password'),
})
type Values = z.infer<typeof schema>

export function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const login = useLogin()
  const { register, handleSubmit, formState } = useForm<Values>({ resolver: zodResolver(schema) })
  const from = (location.state as { from?: string } | null)?.from ?? '/'

  const onSubmit = handleSubmit((values) =>
    login.mutate(values, { onSuccess: () => navigate(from, { replace: true }) }),
  )

  return (
    <AuthLayout
      title="Sign in to your CRM"
      footer={
        <>
          New here? <Link className="font-medium text-brand-600" to="/register">Create an organization</Link>
        </>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {login.isError && (
          <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
            {errorMessage(login.error)}
          </p>
        )}
        <Field label="Email" error={formState.errors.email?.message}>
          {(id, d) => (
            <Input id={id} type="email" autoComplete="email" aria-describedby={d}
              aria-invalid={!!formState.errors.email} {...register('email')} />
          )}
        </Field>
        <Field label="Password" error={formState.errors.password?.message}>
          {(id, d) => (
            <Input id={id} type="password" autoComplete="current-password" aria-describedby={d}
              aria-invalid={!!formState.errors.password} {...register('password')} />
          )}
        </Field>
        <p className="text-right text-sm">
          <Link className="font-medium text-brand-600" to="/forgot-password">Forgot your password?</Link>
        </p>
        <Button type="submit" className="w-full" loading={login.isPending}>
          Sign in
        </Button>
      </form>
    </AuthLayout>
  )
}
