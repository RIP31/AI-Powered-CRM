import { describe, expect, it } from 'vitest'

import { emptyToNull } from './forms'
import { humanize, isoToLocalInput, localInputToIso } from './format'

describe('format helpers', () => {
  it('humanizes enum values', () => {
    expect(humanize('cold_call')).toBe('Cold call')
  })

  it('round-trips datetime-local values', () => {
    const iso = localInputToIso('2026-03-04T09:30')!
    expect(isoToLocalInput(iso)).toBe('2026-03-04T09:30')
    expect(localInputToIso('')).toBeNull()
  })

  it('turns blank strings into null', () => {
    expect(emptyToNull({ a: '', b: '  ', c: 'x', d: 3 })).toEqual({ a: null, b: null, c: 'x', d: 3 })
  })
})
