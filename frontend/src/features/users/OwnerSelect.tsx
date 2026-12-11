import { forwardRef, type SelectHTMLAttributes } from 'react'

import { Select } from '@/components/ui/Form'
import { useAuthStore } from '@/stores/auth'

import { useAssignableUsers } from './api'

/** Owner/assignee picker limited to the people the current user may assign to. */
export const OwnerSelect = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(
  (props, ref) => {
    const users = useAssignableUsers()
    const me = useAuthStore((s) => s.user)
    return (
      <Select ref={ref} {...props}>
        {users.map((u) => (
          <option key={u.id} value={u.id}>
            {u.id === me?.id ? `${u.full_name} (you)` : u.full_name}
          </option>
        ))}
      </Select>
    )
  },
)
OwnerSelect.displayName = 'OwnerSelect'
