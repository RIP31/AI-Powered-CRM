import { CheckCircle2, Download, FileUp, TriangleAlert } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { errorMessage } from '@/api/errors'
import type { ImportReport } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { Table, Td, Th } from '@/components/ui/Table'
import { formatMoney, humanize } from '@/lib/format'

import { downloadTemplate, useImportLeads } from './api'

export function LeadImportPage() {
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [report, setReport] = useState<ImportReport | null>(null)
  const run = useImportLeads()

  const check = (picked: File) => {
    setFile(picked)
    setReport(null)
    run.mutate({ file: picked, dryRun: true }, {
      onSuccess: setReport,
      onError: (e) => toast.error(errorMessage(e)),
    })
  }
  const commit = () => {
    if (!file) return
    run.mutate({ file, dryRun: false }, {
      onSuccess: (r) => { setReport(r); toast.success(`Imported ${r.created} leads`) },
      onError: (e) => toast.error(errorMessage(e)),
    })
  }
  const reset = () => {
    setFile(null)
    setReport(null)
    if (input.current) input.current.value = ''
  }

  return (
    <>
      <PageHeader
        title="Import leads"
        subtitle="Upload a CSV. We check every row first and show you what will happen before anything is saved."
        actions={
          <Button variant="secondary" onClick={() => downloadTemplate().catch((e) => toast.error(errorMessage(e)))}>
            <Download className="size-4" />CSV template
          </Button>
        }
      />
      <Card className="p-6">
        <label className="flex cursor-pointer flex-col items-center gap-2 rounded-lg border-2 border-dashed border-slate-300 px-6 py-10 text-center hover:border-brand-500">
          <FileUp className="size-8 text-slate-400" aria-hidden />
          <span className="font-medium text-slate-900">{file ? file.name : 'Choose a CSV file'}</span>
          <span className="text-sm text-slate-500">
            Needs first_name and last_name columns. Up to 5,000 rows and 2 MB. Common headers like "Company" or
            "Email address" are recognised.
          </span>
          <input
            ref={input}
            type="file"
            accept=".csv,text/csv"
            className="sr-only"
            aria-label="CSV file"
            onChange={(e) => e.target.files?.[0] && check(e.target.files[0])}
          />
        </label>
        {run.isPending && <p className="mt-4 text-sm text-slate-500" role="status">Checking the file…</p>}
      </Card>

      {report && (
        <div className="mt-6 space-y-6">
          <Card className="p-6">
            {report.dry_run ? (
              <div className="flex flex-wrap items-center gap-4">
                <div className="min-w-0 flex-1">
                  <p className="text-lg font-semibold text-slate-900">
                    {report.valid_rows} of {report.total_rows} rows ready to import
                  </p>
                  <p className="text-sm text-slate-500">
                    {report.skipped > 0 ? `${report.skipped} will be skipped (listed below). ` : ''}Nothing has been saved yet.
                    {report.ignored_columns.length > 0 && ` Ignored columns: ${report.ignored_columns.join(', ')}.`}
                  </p>
                </div>
                <Button variant="secondary" onClick={reset}>Choose another file</Button>
                <Button onClick={commit} loading={run.isPending} disabled={report.valid_rows === 0}>
                  Import {report.valid_rows} leads
                </Button>
              </div>
            ) : (
              <div className="flex flex-wrap items-center gap-4">
                <CheckCircle2 className="size-8 text-emerald-600" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="text-lg font-semibold text-slate-900">Imported {report.created} leads</p>
                  <p className="text-sm text-slate-500">
                    {report.skipped > 0 ? `${report.skipped} rows were skipped. ` : ''}New leads are scored automatically.
                  </p>
                </div>
                <Button variant="secondary" onClick={reset}>Import another file</Button>
                <Link to="/leads?sort=-score" className="text-sm font-medium text-brand-700 hover:underline">View leads</Link>
              </div>
            )}
          </Card>

          {report.dry_run && report.preview.length > 0 && (
            <Card>
              <CardHeader title={`Preview (first ${report.preview.length})`} />
              <Table>
                <thead><tr><Th>Name</Th><Th>Email</Th><Th>Company</Th><Th>Source</Th><Th>Value</Th></tr></thead>
                <tbody>
                  {report.preview.map((l, i) => (
                    <tr key={i}>
                      <Td>{l.first_name} {l.last_name}</Td>
                      <Td>{l.email ?? '—'}</Td>
                      <Td>{l.company_name ?? '—'}</Td>
                      <Td>{humanize(l.source ?? 'other')}</Td>
                      <Td>{formatMoney(l.estimated_value)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </Card>
          )}

          {report.errors.length > 0 && (
            <Card>
              <CardHeader title={<span className="flex items-center gap-2"><TriangleAlert className="size-4 text-amber-600" />Rows that will be skipped</span>} />
              <Table>
                <thead><tr><Th>Line</Th><Th>Column</Th><Th>Problem</Th></tr></thead>
                <tbody>
                  {report.errors.slice(0, 200).map((e, i) => (
                    <tr key={i}><Td>{e.row}</Td><Td>{e.field ?? '—'}</Td><Td>{e.message}</Td></tr>
                  ))}
                </tbody>
              </Table>
              {report.errors.length > 200 && (
                <p className="p-4 text-sm text-slate-500">…and {report.errors.length - 200} more.</p>
              )}
            </Card>
          )}
        </div>
      )}
    </>
  )
}
