import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { errorMessage } from '@/api/errors'
import type { Deal, Pipeline } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { Field, Input, Select } from '@/components/ui/Form'
import { Modal } from '@/components/ui/Modal'
import { AccountSelect } from '@/features/accounts/AccountSelect'
import { OwnerSelect } from '@/features/users/OwnerSelect'
import { useAuthStore } from '@/stores/auth'

import { useSaveDeal } from './api'

const schema = z.object({
  name: z.string().trim().min(1, 'Name is required').max(200),
  amount: z.string().regex(/^\d*(\.\d{0,2})?$/, 'Amount, e.g. 12000'),
  currency: z.string().regex(/^[A-Za-z]{3}$/, '3-letter code, e.g. USD'),
  account_id: z.string(),
  stage_id: z.string(),
  expected_close_date: z.string(),
  owner_id: z.string(),
})
type Values = z.infer<typeof schema>

export function DealFormModal({ open, onClose, deal, pipeline, defaultStageId }: {
  open: boolean
  onClose: () => void
  deal?: Deal
  pipeline?: Pipeline
  defaultStageId?: string
}) {
  const me = useAuthStore((s) => s.user)
  const save = useSaveDeal()
  const navigate = useNavigate()
  const openStages = pipeline?.stages.filter((s) => !s.is_won && !s.is_lost) ?? []
  const { register, handleSubmit, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema),
    values: {
      name: deal?.name ?? '',
      amount: deal?.amount ?? '',
      currency: deal?.currency ?? 'USD',
      account_id: deal?.account_id ?? '',
      stage_id: defaultStageId ?? openStages[0]?.id ?? '',
      expected_close_date: deal?.expected_close_date ?? '',
      owner_id: deal?.owner_id ?? me?.id ?? '',
    },
  })

  const onSubmit = handleSubmit((v) => {
    const common = {
      name: v.name,
      amount: v.amount || null,
      currency: v.currency.toUpperCase(),
      account_id: v.account_id || null,
      expected_close_date: v.expected_close_date || null,
      owner_id: v.owner_id,
    }
    save.mutate(
      deal
        ? { id: deal.id, body: common }
        : { body: { ...common, pipeline_id: pipeline?.id ?? null, stage_id: v.stage_id || null } },
      {
        onSuccess: (saved) => {
          toast.success(deal ? 'Deal updated' : 'Deal created')
          onClose()
          if (!deal) navigate(`/deals/${saved.id}`)
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )
  })

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={deal ? 'Edit deal' : 'New deal'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="deal-form" loading={save.isPending}>Save</Button>
        </>
      }
    >
      <form id="deal-form" onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2" noValidate>
        <Field label="Deal name" error={errors.name?.message} className="sm:col-span-2">
          {(id, d) => <Input id={id} aria-describedby={d} {...register('name')} />}
        </Field>
        <Field label="Amount" error={errors.amount?.message}>
          {(id, d) => <Input id={id} inputMode="decimal" aria-describedby={d} {...register('amount')} />}
        </Field>
        <Field label="Currency" error={errors.currency?.message}>
          {(id, d) => <Input id={id} maxLength={3} aria-describedby={d} {...register('currency')} />}
        </Field>
        <Field label="Account">{(id) => <AccountSelect id={id} {...register('account_id')} />}</Field>
        <Field label="Expected close">{(id) => <Input id={id} type="date" {...register('expected_close_date')} />}</Field>
        {!deal && (
          <Field label="Stage">
            {(id) => (
              <Select id={id} {...register('stage_id')}>
                {openStages.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </Select>
            )}
          </Field>
        )}
        <Field label="Owner">{(id) => <OwnerSelect id={id} {...register('owner_id')} />}</Field>
      </form>
    </Modal>
  )
}
