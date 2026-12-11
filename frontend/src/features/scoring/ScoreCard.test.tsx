import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Lead } from '@/api/types'
import { renderWithProviders } from '@/test/utils'

import { ScoreCard } from './ScoreCard'

const lead = (overrides: Partial<Lead> = {}): Lead => ({
  id: 'l1', first_name: 'Ana', last_name: 'Costa', email: null, phone: null, company_name: null,
  job_title: null, source: 'referral', status: 'new', priority: 'high', estimated_value: null,
  notes: null, owner_id: 'u1', converted_at: null, converted_contact_id: null,
  converted_account_id: null, converted_deal_id: null, score: 72, score_band: 'hot',
  score_factors: [
    { key: 'source', label: 'Lead source', detail: 'Referral', impact: 14 },
    { key: 'email', label: 'Email', detail: 'Free email domain', impact: -9 },
  ],
  scored_at: new Date().toISOString(), score_model_version: 'demo-x', created_at: '', updated_at: '',
  ...overrides,
})

describe('ScoreCard', () => {
  it('shows the score, band, demo label and signed factors', () => {
    renderWithProviders(<ScoreCard lead={lead()} />)
    expect(screen.getAllByText('72')).toHaveLength(2) // big number + badge
    expect(screen.getByText('hot')).toBeInTheDocument()
    expect(screen.getByText('Demo model')).toBeInTheDocument()
    expect(screen.getByText('Referral')).toBeInTheDocument()
    expect(screen.getByText('+14')).toBeInTheDocument()
    expect(screen.getByText('−9')).toBeInTheDocument()
  })

  it('explains converted leads are not scored', () => {
    renderWithProviders(<ScoreCard lead={lead({ score: null, score_band: null, status: 'converted' })} />)
    expect(screen.getByText('Converted leads are no longer scored.')).toBeInTheDocument()
  })
})
