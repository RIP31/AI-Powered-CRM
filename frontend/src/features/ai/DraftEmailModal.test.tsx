import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth'
import { jsonResponse, renderWithProviders, testUser } from '@/test/utils'

import { DraftEmailModal } from './DraftEmailModal'

const fetchMock = vi.fn<typeof fetch>()

function route(request: Request): Response {
  const url = new URL(request.url)
  if (url.pathname === '/api/v1/ai/status') {
    return jsonResponse({ provider: 'anthropic', model: 'claude-opus-5-5', drafts_per_hour: 30 })
  }
  if (url.pathname === '/api/v1/ai/email-drafts') {
    return jsonResponse({ subject: 'Next steps', body: 'Hi Ana,\n\nThanks!', provider: 'anthropic', model: 'claude-opus-5-5' })
  }
  if (url.pathname === '/api/v1/activities') return jsonResponse({ id: 'a1' }, 201)
  if (url.pathname === '/api/v1/email/recipient') {
    return jsonResponse({ email: url.searchParams.get('entity_id') === 'none' ? null : 'ana@globex.example' })
  }
  if (url.pathname === '/api/v1/email/send') {
    return jsonResponse({ email_id: 'e1', to_address: 'ana@globex.example', status: 'queued', activity_id: 'a2' }, 202)
  }
  return jsonResponse({ detail: 'not found' }, 404)
}

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockImplementation(async (input) => route(input as Request))
  useAuthStore.getState().setToken('t')
  useAuthStore.getState().setUser(testUser())
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

const bodies = async (path: string) => {
  const calls = fetchMock.mock.calls.map((c) => c[0] as Request).filter((r) => new URL(r.url).pathname === path)
  return Promise.all(calls.map((r) => r.clone().json()))
}

describe('DraftEmailModal', () => {
  it('generates an editable draft and logs it against the record', async () => {
    const onClose = vi.fn()
    renderWithProviders(<DraftEmailModal open onClose={onClose} entityType="deal" entityId="d1" />)
    await userEvent.selectOptions(screen.getByLabelText('Purpose'), 'proposal')
    await userEvent.type(screen.getByLabelText('Anything to include?'), 'Mention the pilot')
    await userEvent.click(screen.getByRole('button', { name: /generate draft/i }))

    const subject = await screen.findByLabelText('Subject')
    expect(subject).toHaveValue('Next steps')
    expect(await bodies('/api/v1/ai/email-drafts')).toEqual([
      { entity_type: 'deal', entity_id: 'd1', purpose: 'proposal', tone: 'friendly', instructions: 'Mention the pilot' },
    ])
    expect(screen.getByText(/Written by claude-opus-5-5/)).toBeInTheDocument()

    await userEvent.clear(subject)
    await userEvent.type(subject, 'Pilot proposal')
    await userEvent.click(screen.getByRole('button', { name: 'Log only' }))
    await waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(await bodies('/api/v1/activities')).toEqual([
      { type: 'email', subject: 'Pilot proposal', body: 'Hi Ana,\n\nThanks!', deal_id: 'd1' },
    ])
  })

  it('sends the edited draft to the record\'s own address', async () => {
    const onClose = vi.fn()
    renderWithProviders(<DraftEmailModal open onClose={onClose} entityType="lead" entityId="l1" />)
    await userEvent.click(screen.getByRole('button', { name: /generate draft/i }))
    const body = await screen.findByLabelText('Body')
    expect(await screen.findByText('ana@globex.example')).toBeInTheDocument()
    await userEvent.type(body, ' See you Tuesday.')
    await userEvent.click(screen.getByRole('button', { name: /send email/i }))
    await waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(await bodies('/api/v1/email/send')).toEqual([
      { entity_type: 'lead', entity_id: 'l1', subject: 'Next steps', body: 'Hi Ana,\n\nThanks! See you Tuesday.' },
    ])
  })

  it('cannot send when the record has no email address', async () => {
    renderWithProviders(<DraftEmailModal open onClose={vi.fn()} entityType="lead" entityId="none" />)
    await userEvent.click(screen.getByRole('button', { name: /generate draft/i }))
    expect(await screen.findByText(/has no email address/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /send email/i })).toBeDisabled()
  })
})
