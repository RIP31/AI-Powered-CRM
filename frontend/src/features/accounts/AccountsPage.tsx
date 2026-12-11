import { Plus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { Pagination } from '@/components/ui/Pagination'
import { SearchInput } from '@/components/ui/SearchInput'
import { EmptyState, ErrorState, Spinner } from '@/components/ui/States'
import { Table, Td, Th } from '@/components/ui/Table'
import { useUserName } from '@/features/users/api'
import { formatMoney } from '@/lib/format'
import { useDebounced } from '@/lib/useDebounced'

import { useAccounts } from './api'
import { AccountFormModal } from './AccountFormModal'

const LIMIT = 25

export function AccountsPage() {
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const [creating, setCreating] = useState(false)
  const q = useDebounced(search)
  const { data, isLoading, error, refetch } = useAccounts({ q: q || undefined, limit: LIMIT, offset })
  const userName = useUserName()

  return (
    <>
      <PageHeader
        title="Accounts"
        subtitle="Companies you sell to"
        actions={<Button onClick={() => setCreating(true)}><Plus className="size-4" />New account</Button>}
      />
      <Card>
        <div className="border-b border-slate-200 p-4">
          <SearchInput value={search} onChange={(v) => { setSearch(v); setOffset(0) }} placeholder="Search accounts" />
        </div>
        {isLoading && <Spinner />}
        {error && <ErrorState error={error} onRetry={() => refetch()} />}
        {data && data.items.length === 0 && (
          <EmptyState title={q ? 'No accounts match your search.' : 'No accounts yet.'} />
        )}
        {data && data.items.length > 0 && (
          <Table>
            <thead>
              <tr><Th>Name</Th><Th>Industry</Th><Th>Location</Th><Th>Revenue</Th><Th>Owner</Th></tr>
            </thead>
            <tbody>
              {data.items.map((a) => (
                <tr key={a.id} className="hover:bg-slate-50">
                  <Td><Link to={`/accounts/${a.id}`} className="font-medium text-brand-700 hover:underline">{a.name}</Link></Td>
                  <Td>{a.industry ?? '—'}</Td>
                  <Td>{[a.city, a.country].filter(Boolean).join(', ') || '—'}</Td>
                  <Td>{formatMoney(a.annual_revenue)}</Td>
                  <Td>{userName(a.owner_id)}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
        {data && <Pagination total={data.total} limit={LIMIT} offset={offset} onChange={setOffset} />}
      </Card>
      <AccountFormModal open={creating} onClose={() => setCreating(false)} />
    </>
  )
}
