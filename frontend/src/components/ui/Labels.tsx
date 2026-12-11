import type { DealStatus, LeadStatus, Priority, TaskStatus } from '@/api/types'
import { humanize } from '@/lib/format'

import { Badge, type Tone } from './Badge'

const leadTones: Record<LeadStatus, Tone> = {
  new: 'blue',
  contacted: 'purple',
  qualified: 'green',
  unqualified: 'gray',
  converted: 'green',
}
const priorityTones: Record<Priority, Tone> = { low: 'gray', medium: 'amber', high: 'red' }
const dealTones: Record<DealStatus, Tone> = { open: 'blue', won: 'green', lost: 'red' }
const taskTones: Record<TaskStatus, Tone> = { open: 'blue', completed: 'green', cancelled: 'gray' }

export const LeadStatusBadge = ({ status }: { status: LeadStatus }) => (
  <Badge tone={leadTones[status]}>{humanize(status)}</Badge>
)
export const PriorityBadge = ({ priority }: { priority: Priority }) => (
  <Badge tone={priorityTones[priority]}>{humanize(priority)}</Badge>
)
export const DealStatusBadge = ({ status }: { status: DealStatus }) => (
  <Badge tone={dealTones[status]}>{humanize(status)}</Badge>
)
export const TaskStatusBadge = ({ status }: { status: TaskStatus }) => (
  <Badge tone={taskTones[status]}>{humanize(status)}</Badge>
)
