import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'

import { errorMessage } from '@/api/errors'
import { PRIORITIES, type Priority, type Task } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { Field, Input, Select, Textarea } from '@/components/ui/Form'
import { Modal } from '@/components/ui/Modal'
import { OwnerSelect } from '@/features/users/OwnerSelect'
import { humanize, isoToLocalInput, localInputToIso } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

import { useSaveTask } from './api'

const schema = z.object({
  title: z.string().trim().min(1, 'Add a title').max(200),
  description: z.string().max(10_000),
  due_at: z.string(),
  priority: z.enum(['low', 'medium', 'high']),
  assignee_id: z.string(),
})
type Values = z.infer<typeof schema>

export function TaskFormModal({ open, onClose, task }: { open: boolean; onClose: () => void; task?: Task }) {
  const me = useAuthStore((s) => s.user)
  const save = useSaveTask()
  const { register, handleSubmit, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema),
    values: {
      title: task?.title ?? '',
      description: task?.description ?? '',
      due_at: isoToLocalInput(task?.due_at),
      priority: task?.priority ?? 'medium',
      assignee_id: task?.assignee_id ?? me?.id ?? '',
    },
  })

  const onSubmit = handleSubmit((v) =>
    save.mutate(
      {
        id: task?.id,
        body: {
          title: v.title,
          description: v.description || null,
          due_at: localInputToIso(v.due_at),
          priority: v.priority as Priority,
          assignee_id: v.assignee_id,
        },
      },
      {
        onSuccess: () => { toast.success(task ? 'Task updated' : 'Task created'); onClose() },
        onError: (e) => toast.error(errorMessage(e)),
      },
    ),
  )

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={task ? 'Edit task' : 'New task'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="task-form" loading={save.isPending}>Save</Button>
        </>
      }
    >
      <form id="task-form" onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2" noValidate>
        <Field label="Title" error={errors.title?.message} className="sm:col-span-2">
          {(id, d) => <Input id={id} aria-describedby={d} {...register('title')} />}
        </Field>
        <Field label="Due" hint="You'll get a reminder at this time">
          {(id, d) => <Input id={id} type="datetime-local" aria-describedby={d} {...register('due_at')} />}
        </Field>
        <Field label="Priority">
          {(id) => (
            <Select id={id} {...register('priority')}>
              {PRIORITIES.map((p) => <option key={p} value={p}>{humanize(p)}</option>)}
            </Select>
          )}
        </Field>
        <Field label="Assign to" className="sm:col-span-2">
          {(id) => <OwnerSelect id={id} {...register('assignee_id')} />}
        </Field>
        <Field label="Details" className="sm:col-span-2">
          {(id) => <Textarea id={id} {...register('description')} />}
        </Field>
      </form>
    </Modal>
  )
}
