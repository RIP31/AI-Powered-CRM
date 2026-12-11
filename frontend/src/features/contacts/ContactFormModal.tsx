import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { errorMessage } from '@/api/errors'
import type { Contact } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Form'
import { Modal } from '@/components/ui/Modal'
import { AccountSelect } from '@/features/accounts/AccountSelect'
import { OwnerSelect } from '@/features/users/OwnerSelect'
import { emptyToNull } from '@/lib/forms'
import { useAuthStore } from '@/stores/auth'

import { useSaveContact } from './api'

const schema = z.object({
  first_name: z.string().trim().min(1, 'Required').max(100),
  last_name: z.string().trim().min(1, 'Required').max(100),
  email: z.union([z.literal(''), z.email('Enter a valid email')]),
  phone: z.string().max(50),
  job_title: z.string().max(150),
  account_id: z.string(),
  owner_id: z.string(),
})
type Values = z.infer<typeof schema>

export function ContactFormModal({ open, onClose, contact, defaultAccountId }: {
  open: boolean
  onClose: () => void
  contact?: Contact
  defaultAccountId?: string
}) {
  const me = useAuthStore((s) => s.user)
  const save = useSaveContact()
  const navigate = useNavigate()
  const { register, handleSubmit, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema),
    values: {
      first_name: contact?.first_name ?? '',
      last_name: contact?.last_name ?? '',
      email: contact?.email ?? '',
      phone: contact?.phone ?? '',
      job_title: contact?.job_title ?? '',
      account_id: contact?.account_id ?? defaultAccountId ?? '',
      owner_id: contact?.owner_id ?? me?.id ?? '',
    },
  })

  const onSubmit = handleSubmit((values) => {
    const body = emptyToNull(values)
    save.mutate(
      {
        id: contact?.id,
        body: { ...body, first_name: values.first_name, last_name: values.last_name,
          owner_id: values.owner_id },
      },
      {
        onSuccess: (saved) => {
          toast.success(contact ? 'Contact updated' : 'Contact created')
          onClose()
          if (!contact) navigate(`/contacts/${saved.id}`)
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )
  })

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={contact ? 'Edit contact' : 'New contact'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="contact-form" loading={save.isPending}>Save</Button>
        </>
      }
    >
      <form id="contact-form" onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2" noValidate>
        <Field label="First name" error={errors.first_name?.message}>
          {(id, d) => <Input id={id} aria-describedby={d} {...register('first_name')} />}
        </Field>
        <Field label="Last name" error={errors.last_name?.message}>
          {(id, d) => <Input id={id} aria-describedby={d} {...register('last_name')} />}
        </Field>
        <Field label="Email" error={errors.email?.message}>
          {(id, d) => <Input id={id} type="email" aria-describedby={d} {...register('email')} />}
        </Field>
        <Field label="Phone">{(id) => <Input id={id} {...register('phone')} />}</Field>
        <Field label="Job title">{(id) => <Input id={id} {...register('job_title')} />}</Field>
        <Field label="Account">{(id) => <AccountSelect id={id} {...register('account_id')} />}</Field>
        <Field label="Owner">{(id) => <OwnerSelect id={id} {...register('owner_id')} />}</Field>
      </form>
    </Modal>
  )
}
