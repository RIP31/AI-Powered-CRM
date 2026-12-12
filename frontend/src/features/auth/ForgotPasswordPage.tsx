import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router'
import { z } from 'zod'

import { errorMessage } from '@/api/errors'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Form'

import { useForgotPassword } from './api'
import { AuthLayout } from './AuthLayout'

const schema = z.object({ email: z.email('Enter a valid email') })
type Values = z.infer<typeof schema>

export function ForgotPasswordPage() {
  const forgot = useForgotPassword()
  const { register, handleSubmit, formState: { errors }, getValues } = useForm<Values>({
    resolver: zodResolver(schema),
  })
  const onSubmit = handleSubmit((values) => forgot.mutate(values))
  const backToSignIn = <Link className="font-medium text-brand-600" to="/login">Back to sign in</Link>

  return (
    <AuthLayout title="Reset your password" footer={backToSignIn}>
      {forgot.isSuccess ? (
        <div role="status" className="space-y-2 text-sm text-slate-700">
          <p>
            If an account uses <strong>{getValues('email')}</strong>, we've sent it a link to choose
            a new password. The link works once and expires in 30 minutes.
          </p>
          <p className="text-slate-500">No email? Check your spam folder, or ask your admin.</p>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <p className="text-sm text-slate-600">
            Enter the email you sign in with and we'll send you a reset link.
          </p>
          {forgot.isError && (
            <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
              {errorMessage(forgot.error)}
            </p>
          )}
          <Field label="Email" error={errors.email?.message}>
            {(id, d) => (
              <Input id={id} type="email" autoComplete="email" aria-describedby={d}
                aria-invalid={!!errors.email} {...register('email')} />
            )}
          </Field>
          <Button type="submit" className="w-full" loading={forgot.isPending}>
            Send reset link
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
