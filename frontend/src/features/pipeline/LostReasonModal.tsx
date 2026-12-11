import { useState } from 'react'

import { Button } from '@/components/ui/Button'
import { Field, Textarea } from '@/components/ui/Form'
import { Modal } from '@/components/ui/Modal'

export function LostReasonModal({ open, onCancel, onConfirm, loading }: {
  open: boolean
  onCancel: () => void
  onConfirm: (reason: string) => void
  loading?: boolean
}) {
  const [reason, setReason] = useState('')
  return (
    <Modal
      open={open}
      onClose={onCancel}
      title="Why was this deal lost?"
      footer={
        <>
          <Button variant="secondary" onClick={onCancel}>Cancel</Button>
          <Button variant="danger" disabled={!reason.trim()} loading={loading}
            onClick={() => onConfirm(reason.trim())}>
            Mark as lost
          </Button>
        </>
      }
    >
      <Field label="Reason" hint="Used later to spot patterns in lost deals">
        {(id, d) => (
          <Textarea id={id} aria-describedby={d} value={reason} autoFocus
            onChange={(e) => setReason(e.target.value)} placeholder="e.g. Chose a competitor on price" />
        )}
      </Field>
    </Modal>
  )
}
