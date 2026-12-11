import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { errorMessage } from '@/api/errors'
import type { Account } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { Field, Input, Textarea } from '@/components/ui/Form'
import { Modal } from '@/components/ui/Modal'
import { OwnerSelect } from '@/features/users/OwnerSelect'
import { emptyToNull } from '@/lib/forms'
import { useAuthStore } from '@/stores/auth'

import { useSaveAccount } from './api'

const schema = z.object({
  name: z.string().trim().min(1, 'Name is required').max(200),
  industry: z.string().max(100),
  website: z.string().max(300),
  phone: z.string().max(50),
  employee_count: z.string().regex(/^\d*$/, 'Whole number'),
  annual_revenue: z.string().regex(/^\d*(\.\d{0,2})?$/, 'Amount, e.g. 250000'),
  city: z.string().max(100),
  country: z.string().max(100),
  notes: z.string().max(10_000),
  owner_id: z.string(),
})
type Values = z.infer<typeof schema>

export function AccountFormModal({ open, onClose, account }: {
  open: boolean
  onClose: () => void
  account?: Account
}) {
  const me = useAuthStore((s) => s.user)
  const save = useSaveAccount()
  const navigate = useNavigate()
  const { register, handleSubmit, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema),
    values: {
      name: account?.name ?? '',
      industry: account?.industry ?? '',
      website: account?.website ?? '',
      phone: account?.phone ?? '',
      employee_count: account?.employee_count?.toString() ?? '',
      annual_revenue: account?.annual_revenue ?? '',
      city: account?.city ?? '',
      country: account?.country ?? '',
      notes: account?.notes ?? '',
      owner_id: account?.owner_id ?? me?.id ?? '',
    },
  })

  const onSubmit = handleSubmit((values) => {
    const body = emptyToNull(values)
    save.mutate(
      {
        id: account?.id,
        body: {
          ...body,
          name: values.name,
          owner_id: values.owner_id,
          employee_count: values.employee_count ? Number(values.employee_count) : null,
        },
      },
      {
        onSuccess: (saved) => {
          toast.success(account ? 'Account updated' : 'Account created')
          onClose()
          if (!account) navigate(`/accounts/${saved.id}`)
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )
  })

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={account ? 'Edit account' : 'New account'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="account-form" loading={save.isPending}>Save</Button>
        </>
      }
    >
      <form id="account-form" onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2" noValidate>
        <Field label="Company name" error={errors.name?.message} className="sm:col-span-2">
          {(id, d) => <Input id={id} aria-describedby={d} {...register('name')} />}
        </Field>
        <Field label="Industry">{(id) => <Input id={id} {...register('industry')} />}</Field>
        <Field label="Website">{(id) => <Input id={id} placeholder="https://" {...register('website')} />}</Field>
        <Field label="Phone">{(id) => <Input id={id} {...register('phone')} />}</Field>
        <Field label="Employees" error={errors.employee_count?.message}>
          {(id, d) => <Input id={id} inputMode="numeric" aria-describedby={d} {...register('employee_count')} />}
        </Field>
        <Field label="Annual revenue" error={errors.annual_revenue?.message}>
          {(id, d) => <Input id={id} inputMode="decimal" aria-describedby={d} {...register('annual_revenue')} />}
        </Field>
        <Field label="Owner">{(id) => <OwnerSelect id={id} {...register('owner_id')} />}</Field>
        <Field label="City">{(id) => <Input id={id} {...register('city')} />}</Field>
        <Field label="Country">{(id) => <Input id={id} {...register('country')} />}</Field>
        <Field label="Notes" className="sm:col-span-2">
          {(id) => <Textarea id={id} {...register('notes')} />}
        </Field>
      </form>
    </Modal>
  )
}
