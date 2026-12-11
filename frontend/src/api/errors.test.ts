import { describe, expect, it } from 'vitest'

import { toApiError } from './errors'

describe('toApiError', () => {
  it('uses the problem detail', () => {
    const e = toApiError(409, { title: 'Conflict', detail: 'A contact with this email already exists' })
    expect(e.status).toBe(409)
    expect(e.message).toBe('A contact with this email already exists')
  })

  it('names the field for validation errors', () => {
    const e = toApiError(422, {
      detail: 'Request validation failed',
      errors: [{ loc: ['body', 'password'], msg: 'String should have at least 12 characters' }],
    })
    expect(e.message).toBe('password: String should have at least 12 characters')
  })

  it('falls back to the status', () => {
    expect(toApiError(500, undefined).message).toBe('Request failed (500)')
  })
})
