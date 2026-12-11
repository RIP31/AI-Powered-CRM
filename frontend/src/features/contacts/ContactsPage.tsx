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
import { useAccounts } from '@/features/accounts/api'
import { useUserName } from '@/features/users/api'
import { fullName } from '@/lib/format'
import { useDebounced } from '@/lib/useDebounced'

import { useContacts } from './api'
import { ContactFormModal } from './ContactFormModal'

const LIMIT = 25

export function ContactsPage() {
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const [creating, setCreating] = useState(false)
  const q = useDebounced(search)
  const { data, isLoading, error, refetch } = useContacts({ q: q || undefined, limit: LIMIT, offset })
  const accounts = useAccounts({ limit: 100 })
  const accountName = (id: string | null) => accounts.data?.items.find((a) => a.id === id)?.name
  const userName = useUserName()

  return (
    <>
      <PageHeader
        title="Contacts"
        subtitle="People at your accounts"
        actions={<Button onClick={() => setCreating(true)}><Plus className="size-4" />New contact</Button>}
      />
      <Card>
        <div className="border-b border-slate-200 p-4">
          <SearchInput value={search} onChange={(v) => { setSearch(v); setOffset(0) }} placeholder="Search name or email" />
        </div>
        {isLoading && <Spinner />}
        {error && <ErrorState error={error} onRetry={() => refetch()} />}
        {data && data.items.length === 0 && (
          <EmptyState title={q ? 'No contacts match your search.' : 'No contacts yet.'} />
        )}
        {data && data.items.length > 0 && (
          <Table>
            <thead>
              <tr><Th>Name</Th><Th>Title</Th><Th>Account</Th><Th>Email</Th><Th>Owner</Th></tr>
            </thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.id} className="hover:bg-slate-50">
                  <Td><Link to={`/contacts/${c.id}`} className="font-medium text-brand-700 hover:underline">{fullName(c)}</Link></Td>
                  <Td>{c.job_title ?? '—'}</Td>
                  <Td>
                    {c.account_id ? (
                      <Link to={`/accounts/${c.account_id}`} className="hover:underline">{accountName(c.account_id) ?? 'View'}</Link>
                    ) : '—'}
                  </Td>
                  <Td>{c.email ?? '—'}</Td>
                  <Td>{userName(c.owner_id)}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
        {data && <Pagination total={data.total} limit={LIMIT} offset={offset} onChange={setOffset} />}
      </Card>
      <ContactFormModal open={creating} onClose={() => setCreating(false)} />
    </>
  )
}
