/** An API failure, carrying the RFC 9457 problem-details fields the backend returns. */
export class ApiError extends Error {
  readonly status: number
  readonly fieldErrors: { loc: (string | number)[]; msg: string }[]

  constructor(status: number, message: string, fieldErrors: ApiError['fieldErrors'] = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

interface Problem {
  title?: string
  detail?: string | unknown
  errors?: { loc: (string | number)[]; msg: string }[]
}

export function toApiError(status: number, body: unknown): ApiError {
  const problem = (body ?? {}) as Problem
  if (problem.errors?.length) {
    const first = problem.errors[0]
    const field = first.loc.filter((part) => part !== 'body').join('.')
    const message = field ? `${field}: ${first.msg}` : first.msg
    return new ApiError(status, message, problem.errors)
  }
  const detail = typeof problem.detail === 'string' ? problem.detail : undefined
  return new ApiError(status, detail ?? problem.title ?? `Request failed (${status})`)
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message
  return 'Something went wrong'
}
