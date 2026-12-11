import { useState } from 'react'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'

import { errorMessage } from '@/api/errors'
import type { Lead } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Form'
import { fullName } from '@/lib/format'

import { Modal } from '@/components/ui/Modal'

import { useConvertLead } from './api'

export function ConvertLeadModal({ lead, open, onClose }: { lead: Lead; open: boolean; onClose: () => void }) {
  const convert = useConvertLead()
  const navigate = useNavigate()
  const [createAccount, setCreateAccount] = useState(!!lead.company_name)
  const [createDeal, setCreateDeal] = useState(true)
  const [dealName, setDealName] = useState(`${lead.company_name ?? fullName(lead)} deal`)
  const [amount, setAmount] = useState(lead.estimated_value ?? '')

  const submit = () =>
    convert.mutate(
      {
        id: lead.id,
        body: {
          create_account: createAccount,
          create_deal: createDeal,
          deal_name: createDeal ? dealName : null,
          deal_amount: createDeal && amount ? amount : null,
        },
      },
      {
        onSuccess: (result) => {
          toast.success('Lead converted')
          onClose()
          navigate(result.deal_id ? `/deals/${result.deal_id}` : `/contacts/${result.contact_id}`)
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Convert ${fullName(lead)}`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button onClick={submit} loading={convert.isPending}>Convert lead</Button>
        </>
      }
    >
      <div className="space-y-4 text-sm">
        <p className="text-slate-600">
          This creates a contact for {fullName(lead)} and closes the lead. Their activity history moves to the contact.
          It all happens together, so if any part fails, nothing changes.
        </p>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={createAccount} disabled={!lead.company_name}
            onChange={(e) => setCreateAccount(e.target.checked)} />
          {lead.company_name ? <>Create account <strong>{lead.company_name}</strong></> : 'No company on this lead, so no account'}
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={createDeal} onChange={(e) => setCreateDeal(e.target.checked)} />
          Create a deal in the default pipeline
        </label>
        {createDeal && (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Deal name">{(id) => <Input id={id} value={dealName} onChange={(e) => setDealName(e.target.value)} />}</Field>
            <Field label="Amount">{(id) => <Input id={id} inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />}</Field>
          </div>
        )}
      </div>
    </Modal>
  )
}
