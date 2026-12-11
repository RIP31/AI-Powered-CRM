import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { errorMessage } from '@/api/errors'
import { type Lead, LEAD_SOURCES, LEAD_STATUSES, PRIORITIES } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { Field, Input, Select, Textarea } from '@/components/ui/Form'
import { Modal } from '@/components/ui/Modal'
import { OwnerSelect } from '@/features/users/OwnerSelect'
import { emptyToNull } from '@/lib/forms'
import { humanize } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

import { useSaveLead } from './api'

const schema = z.object({
  first_name: z.string().trim().min(1, 'Required').max(100),
  last_name: z.string().trim().min(1, 'Required').max(100),
  email: z.union([z.literal(''), z.email('Enter a valid email')]),
  phone: z.string().max(50),
  company_name: z.string().max(200),
  job_title: z.string().max(150),
  source: z.enum(LEAD_SOURCES as [string, ...string[]]),
  status: z.enum(LEAD_STATUSES.filter((s) => s !== 'converted') as [string, ...string[]]),
  priority: z.enum(PRIORITIES as [string, ...string[]]),
  estimated_value: z.string().regex(/^\d*(\.\d{0,2})?$/, 'Amount, e.g. 5000'),
  notes: z.string().max(10_000),
  owner_id: z.string(),
})
type Values = z.infer<typeof schema>

export function LeadFormModal({ open, onClose, lead }: { open: boolean; onClose: () => void; lead?: Lead }) {
  const me = useAuthStore((s) => s.user)
  const save = useSaveLead()
  const navigate = useNavigate()
  const { register, handleSubmit, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema),
    values: {
      first_name: lead?.first_name ?? '',
      last_name: lead?.last_name ?? '',
      email: lead?.email ?? '',
      phone: lead?.phone ?? '',
      company_name: lead?.company_name ?? '',
      job_title: lead?.job_title ?? '',
      source: lead?.source ?? 'website',
      status: lead?.status ?? 'new',
      priority: lead?.priority ?? 'medium',
      estimated_value: lead?.estimated_value ?? '',
      notes: lead?.notes ?? '',
      owner_id: lead?.owner_id ?? me?.id ?? '',
    },
  })

  const onSubmit = handleSubmit((values) => {
    const body = emptyToNull(values)
    const { owner_id, ...rest } = body
    save.mutate(
      {
        id: lead?.id,
        // Ownership changes on existing leads go through "Assign", which records the handover.
        body: {
          ...rest,
          first_name: values.first_name,
          last_name: values.last_name,
          source: values.source as Lead['source'],
          status: values.status as Lead['status'],
          priority: values.priority as Lead['priority'],
          ...(lead ? {} : { owner_id }),
        },
      },
      {
        onSuccess: (saved) => {
          toast.success(lead ? 'Lead updated' : 'Lead created')
          onClose()
          if (!lead) navigate(`/leads/${saved.id}`)
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )
  })

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={lead ? 'Edit lead' : 'New lead'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="lead-form" loading={save.isPending}>Save</Button>
        </>
      }
    >
      <form id="lead-form" onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2" noValidate>
        <Field label="First name" error={errors.first_name?.message}>
          {(id, d) => <Input id={id} aria-describedby={d} {...register('first_name')} />}
        </Field>
        <Field label="Last name" error={errors.last_name?.message}>
          {(id, d) => <Input id={id} aria-describedby={d} {...register('last_name')} />}
        </Field>
        <Field label="Company">{(id) => <Input id={id} {...register('company_name')} />}</Field>
        <Field label="Job title">{(id) => <Input id={id} {...register('job_title')} />}</Field>
        <Field label="Email" error={errors.email?.message}>
          {(id, d) => <Input id={id} type="email" aria-describedby={d} {...register('email')} />}
        </Field>
        <Field label="Phone">{(id) => <Input id={id} {...register('phone')} />}</Field>
        <Field label="Source">
          {(id) => (
            <Select id={id} {...register('source')}>
              {LEAD_SOURCES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
            </Select>
          )}
        </Field>
        <Field label="Status">
          {(id) => (
            <Select id={id} {...register('status')}>
              {LEAD_STATUSES.filter((s) => s !== 'converted').map((s) => (
                <option key={s} value={s}>{humanize(s)}</option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="Priority">
          {(id) => (
            <Select id={id} {...register('priority')}>
              {PRIORITIES.map((p) => <option key={p} value={p}>{humanize(p)}</option>)}
            </Select>
          )}
        </Field>
        <Field label="Estimated value" error={errors.estimated_value?.message}>
          {(id, d) => <Input id={id} inputMode="decimal" aria-describedby={d} {...register('estimated_value')} />}
        </Field>
        {!lead && <Field label="Owner">{(id) => <OwnerSelect id={id} {...register('owner_id')} />}</Field>}
        <Field label="Notes" className="sm:col-span-2">{(id) => <Textarea id={id} {...register('notes')} />}</Field>
      </form>
    </Modal>
  )
}
