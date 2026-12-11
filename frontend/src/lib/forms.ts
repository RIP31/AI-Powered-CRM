/** Turn empty form strings into null, so optional API fields are cleared rather than "". */
export function emptyToNull<T extends Record<string, unknown>>(values: T): {
  [K in keyof T]: T[K] extends string ? string | null : T[K]
} {
  const out: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(values)) {
    out[key] = typeof value === 'string' && value.trim() === '' ? null : value
  }
  return out as never
}
