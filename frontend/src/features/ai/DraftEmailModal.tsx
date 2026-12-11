import { Copy, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { errorMessage } from '@/api/errors'
import type { EmailDraftRequest } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { Field, Input, Select, Textarea } from '@/components/ui/Form'
import { Modal } from '@/components/ui/Modal'
import { useLogActivity } from '@/features/activities/api'

import { useAIStatus, useDraftEmail } from './api'

type Purpose = NonNullable<EmailDraftRequest['purpose']>
type Tone = NonNullable<EmailDraftRequest['tone']>
const PURPOSES: [Purpose, string][] = [
  ['intro', 'Introduction'],
  ['follow_up', 'Follow-up'],
  ['meeting_request', 'Ask for a meeting'],
  ['proposal', 'Proposal / next step'],
  ['re_engage', 'Re-engage'],
]
const TONES: [Tone, string][] = [['friendly', 'Friendly'], ['formal', 'Formal'], ['concise', 'Concise']]

interface Props {
  open: boolean
  onClose: () => void
  entityType: EmailDraftRequest['entity_type']
  entityId: string
  recipientEmail?: string | null
}

export function DraftEmailModal({ open, onClose, entityType, entityId, recipientEmail }: Props) {
  const [purpose, setPurpose] = useState<Purpose>('follow_up')
  const [tone, setTone] = useState<Tone>('friendly')
  const [notes, setNotes] = useState('')
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const [hasDraft, setHasDraft] = useState(false)
  const status = useAIStatus()
  const draft = useDraftEmail()
  const log = useLogActivity()
  const offline = status.data?.provider === 'template'

  const generate = () =>
    draft.mutate(
      { entity_type: entityType, entity_id: entityId, purpose, tone, instructions: notes.trim() || null },
      {
        onSuccess: (d) => { setSubject(d.subject); setBody(d.body); setHasDraft(true) },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )
  const copy = async () => {
    await navigator.clipboard.writeText(`Subject: ${subject}\n\n${body}`)
    toast.success('Copied to clipboard')
  }
  const logIt = () =>
    log.mutate(
      { type: 'email', subject, body, [`${entityType}_id`]: entityId },
      {
        onSuccess: () => { toast.success('Logged as an email activity'); onClose() },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Draft an email"
      footer={
        hasDraft ? (
          <>
            <Button variant="secondary" onClick={generate} loading={draft.isPending}>Regenerate</Button>
            <Button variant="secondary" onClick={copy}><Copy className="size-4" />Copy</Button>
            <Button onClick={logIt} loading={log.isPending}>Log as sent email</Button>
          </>
        ) : (
          <>
            <Button variant="secondary" onClick={onClose}>Cancel</Button>
            <Button onClick={generate} loading={draft.isPending}><Sparkles className="size-4" />Generate draft</Button>
          </>
        )
      }
    >
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Purpose">
            {(id) => (
              <Select id={id} value={purpose} onChange={(e) => setPurpose(e.target.value as Purpose)}>
                {PURPOSES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </Select>
            )}
          </Field>
          <Field label="Tone">
            {(id) => (
              <Select id={id} value={tone} onChange={(e) => setTone(e.target.value as Tone)}>
                {TONES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </Select>
            )}
          </Field>
        </div>
        <Field label="Anything to include?" hint="Optional, e.g. “mention the demo on Tuesday”">
          {(id, describedBy) => (
            <Textarea id={id} aria-describedby={describedBy} rows={2} maxLength={1000} value={notes} onChange={(e) => setNotes(e.target.value)} />
          )}
        </Field>
        {hasDraft && (
          <div className="space-y-3 border-t border-slate-200 pt-4">
            {recipientEmail && <p className="text-sm text-slate-500">To: {recipientEmail}</p>}
            <Field label="Subject">{(id) => <Input id={id} value={subject} onChange={(e) => setSubject(e.target.value)} />}</Field>
            <Field label="Body">{(id) => <Textarea id={id} rows={10} value={body} onChange={(e) => setBody(e.target.value)} />}</Field>
          </div>
        )}
        <p className="text-xs text-slate-500">
          {offline
            ? 'Offline template mode: no AI provider is configured, so drafts come from a simple template.'
            : `Written by ${status.data?.model ?? 'an AI model'}. Check every fact before you send it.`}{' '}
          Nothing is sent from here.
        </p>
      </div>
    </Modal>
  )
}
