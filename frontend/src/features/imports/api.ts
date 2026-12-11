import { useMutation, useQueryClient } from '@tanstack/react-query'

import { api, authFetch, unwrap } from '@/api/client'
import type { ImportReport } from '@/api/types'

export function useImportLeads() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ file, dryRun }: { file: File; dryRun: boolean }): Promise<ImportReport> => {
      const form = new FormData()
      form.append('file', file)
      return unwrap(
        await api.POST('/api/v1/imports/leads', {
          params: { query: { dry_run: dryRun } },
          // The generated type says string; multipart needs the real FormData, sent as-is.
          body: form as unknown as { file: string },
          bodySerializer: (body) => body as unknown as FormData,
        }),
      )
    },
    onSuccess: (report) => {
      if (!report.dry_run) qc.invalidateQueries({ queryKey: ['leads'] })
    },
  })
}

/** Download the CSV template (the request needs the access token, so no plain link). */
export async function downloadTemplate() {
  const response = await authFetch(new Request(`${window.location.origin}/api/v1/imports/leads/template`))
  if (!response.ok) throw new Error('Could not download the template')
  const url = URL.createObjectURL(await response.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = 'leads-template.csv'
  a.click()
  URL.revokeObjectURL(url)
}
