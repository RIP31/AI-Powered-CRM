import { forwardRef, type SelectHTMLAttributes } from 'react'

import { Select } from '@/components/ui/Form'

import { useAccounts } from './api'

/** Account picker (first 100 by name). A typeahead replaces this once lists get large. */
export const AccountSelect = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(
  (props, ref) => {
    const { data } = useAccounts({ limit: 100 })
    return (
      <Select ref={ref} {...props}>
        <option value="">No account</option>
        {data?.items.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
      </Select>
    )
  },
)
AccountSelect.displayName = 'AccountSelect'
