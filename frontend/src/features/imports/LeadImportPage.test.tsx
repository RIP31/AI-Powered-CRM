import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth'
import { jsonResponse, renderWithProviders, testUser } from '@/test/utils'

import { LeadImportPage } from './LeadImportPage'

const fetchMock = vi.fn<typeof fetch>()
const report = (dryRun: boolean) => ({
  dry_run: dryRun, total_rows: 3, valid_rows: 2, created: dryRun ? 0 : 2, skipped: 1,
  errors: [{ row: 3, field: 'email', message: 'A lead with this email already exists' }],
  ignored_columns: ['Colour'],
  preview: [{ first_name: 'Ana', last_name: 'Costa', email: 'ana@x.example.com', company_name: 'Globex', source: 'referral', estimated_value: '1000' }],
  lead_ids: [],
})

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockImplementation(async (input) => {
    const url = new URL((input as Request).url)
    return jsonResponse(report(url.searchParams.get('dry_run') !== 'false'))
  })
  useAuthStore.getState().setToken('t')
  useAuthStore.getState().setUser(testUser())
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

describe('LeadImportPage', () => {
  it('previews first, then imports on confirmation', async () => {
    renderWithProviders(<LeadImportPage />)
    const file = new File(['first_name,last_name\nAna,Costa\n'], 'leads.csv', { type: 'text/csv' })
    await userEvent.upload(screen.getByLabelText('CSV file'), file)

    expect(await screen.findByText('2 of 3 rows ready to import')).toBeInTheDocument()
    expect(screen.getByText('A lead with this email already exists')).toBeInTheDocument()
    expect(screen.getByText(/Ignored columns: Colour/)).toBeInTheDocument()
    const first = fetchMock.mock.calls[0][0] as Request
    expect(new URL(first.url).searchParams.get('dry_run')).toBe('true')
    expect(first.headers.get('Content-Type')).toMatch(/^multipart\/form-data/)

    await userEvent.click(screen.getByRole('button', { name: 'Import 2 leads' }))
    expect(await screen.findByText('Imported 2 leads')).toBeInTheDocument()
    expect(new URL((fetchMock.mock.calls[1][0] as Request).url).searchParams.get('dry_run')).toBe('false')
  })
})
