/**
 * RFC 9457 problem details.
 *
 * The API answers with `application/problem+json`. The frontend branches on the
 * frozen `type` slug, never on the human-readable title, because `detail` and
 * `title` are localised through `Accept-Language`
 * (design/p0-auth-and-contract.md §4).
 */
export type ProblemDetails = {
  type: string
  title: string
  status: number
  detail?: string
  instance?: string
  reason?: string
  errors?: unknown
}

export class ApiError extends Error {
  readonly problem: ProblemDetails
  /** The `Retry-After` header, in seconds, when the API sent one. */
  readonly retryAfter: number | null

  constructor(problem: ProblemDetails, retryAfter: number | null = null) {
    super(problem.title)
    this.name = 'ApiError'
    this.problem = problem
    this.retryAfter = retryAfter
  }

  /** The frozen slug, for example `tenant_header_missing`. */
  get slug(): string {
    return this.problem.type.replace(/^\/problems\//, '')
  }
}

export function isProblemDetails(value: unknown): value is ProblemDetails {
  if (typeof value !== 'object' || value === null) return false
  const candidate = value as Partial<ProblemDetails>
  return (
    typeof candidate.type === 'string' &&
    typeof candidate.title === 'string' &&
    typeof candidate.status === 'number'
  )
}

/** A problem the API could not describe, for example a gateway timeout. */
export function fallbackProblem(status: number): ProblemDetails {
  return {
    type: '/problems/unexpected',
    title: 'The request could not be completed.',
    status
  }
}
