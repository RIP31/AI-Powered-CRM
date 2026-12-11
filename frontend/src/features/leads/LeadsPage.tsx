import { Plus, Upload } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { LEAD_SOURCES, LEAD_STATUSES, type LeadSource, type LeadStatus, PRIORITIES, type Priority } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Select } from '@/components/ui/Form'
import { LeadStatusBadge, PriorityBadge } from '@/components/ui/Labels'
import { PageHeader } from '@/components/ui/PageHeader'
import { Pagination } from '@/components/ui/Pagination'
import { SearchInput } from '@/components/ui/SearchInput'
import { EmptyState, ErrorState, Spinner } from '@/components/ui/States'
import { Table, Td, Th } from '@/components/ui/Table'
import { ScoreBadge } from '@/features/scoring/ScoreBadge'
import { useUserName } from '@/features/users/api'
import { formatDate, formatMoney, fullName, humanize } from '@/lib/format'
import { can } from '@/lib/permissions'
import { useDebounced } from '@/lib/useDebounced'
import { useAuthStore } from '@/stores/auth'

import { useLeads } from './api'
import { LeadFormModal } from './LeadFormModal'

const LIMIT = 25
const SORTS = [['-created_at', 'Newest first'], ['-score', 'Highest score'], ['score', 'Lowest score'], ['-estimated_value', 'Highest value']] as const

export function LeadsPage() {
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<LeadStatus | ''>('')
  const [source, setSource] = useState<LeadSource | ''>('')
  const [priority, setPriority] = useState<Priority | ''>('')
  const [offset, setOffset] = useState(0)
  const [params, setParams] = useSearchParams()
  const sort = params.get('sort') ?? '-created_at'
  const role = useAuthStore((s) => s.user?.role)
  const [creating, setCreating] = useState(false)
  const q = useDebounced(search)
  const userName = useUserName()
  const { data, isLoading, error, refetch } = useLeads({
    q: q || undefined,
    status: status || undefined,
    source: source || undefined,
    priority: priority || undefined,
    sort,
    limit: LIMIT,
    offset,
  })
  const filtered = !!(q || status || source || priority)
  const reset = () => setOffset(0)

  return (
    <>
      <PageHeader
        title="Leads"
        subtitle="Prospects to qualify and convert"
        actions={
          <>
            {can.importData(role) && (
              <Link to="/leads/import" className="inline-flex h-9 items-center gap-2 rounded-md border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 hover:bg-slate-50">
                <Upload className="size-4" />Import CSV
              </Link>
            )}
            <Button onClick={() => setCreating(true)}><Plus className="size-4" />New lead</Button>
          </>
        }
      />
      <Card>
        <div className="flex flex-wrap gap-3 border-b border-slate-200 p-4">
          <SearchInput value={search} onChange={(v) => { setSearch(v); reset() }} placeholder="Search name, email, company" />
          <Select aria-label="Status" className="w-auto" value={status} onChange={(e) => { setStatus(e.target.value as LeadStatus); reset() }}>
            <option value="">All statuses</option>
            {LEAD_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
          </Select>
          <Select aria-label="Source" className="w-auto" value={source} onChange={(e) => { setSource(e.target.value as LeadSource); reset() }}>
            <option value="">All sources</option>
            {LEAD_SOURCES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
          </Select>
          <Select aria-label="Priority" className="w-auto" value={priority} onChange={(e) => { setPriority(e.target.value as Priority); reset() }}>
            <option value="">All priorities</option>
            {PRIORITIES.map((p) => <option key={p} value={p}>{humanize(p)}</option>)}
          </Select>
          <Select aria-label="Sort" className="w-auto" value={sort} onChange={(e) => { setParams({ sort: e.target.value }, { replace: true }); reset() }}>
            {SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </Select>
        </div>
        {isLoading && <Spinner />}
        {error && <ErrorState error={error} onRetry={() => refetch()} />}
        {data && data.items.length === 0 && (
          <EmptyState title={filtered ? 'No leads match these filters.' : 'No leads yet.'} />
        )}
        {data && data.items.length > 0 && (
          <Table>
            <thead>
              <tr><Th>Name</Th><Th>Score</Th><Th>Company</Th><Th>Status</Th><Th>Priority</Th><Th>Source</Th><Th>Value</Th><Th>Owner</Th><Th>Created</Th></tr>
            </thead>
            <tbody>
              {data.items.map((l) => (
                <tr key={l.id} className="hover:bg-slate-50">
                  <Td><Link to={`/leads/${l.id}`} className="font-medium text-brand-700 hover:underline">{fullName(l)}</Link></Td>
                  <Td><ScoreBadge score={l.score} band={l.score_band} /></Td>
                  <Td>{l.company_name ?? '—'}</Td>
                  <Td><LeadStatusBadge status={l.status} /></Td>
                  <Td><PriorityBadge priority={l.priority} /></Td>
                  <Td>{humanize(l.source)}</Td>
                  <Td>{formatMoney(l.estimated_value)}</Td>
                  <Td>{userName(l.owner_id)}</Td>
                  <Td>{formatDate(l.created_at)}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
        {data && <Pagination total={data.total} limit={LIMIT} offset={offset} onChange={setOffset} />}
      </Card>
      <LeadFormModal open={creating} onClose={() => setCreating(false)} />
    </>
  )
}
