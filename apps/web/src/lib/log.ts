import { ApiError } from '@/lib/api/errors'

/**
 * The web server's log: one JSON line for each fault, with the names the API's
 * log uses, so `request_id` finds the same request in both.
 *
 * Only faults are written. A refusal the page explains (a wrong password, no
 * permission, not found) is an answer, and the API has recorded it. Never
 * written: an address with its query (an email link carries its secret there),
 * a body, a token, an email or a name.
 *
 * It goes to the error stream directly. `console.error` in a Server Component
 * is repeated in the browser by `next dev`, which reports it as an issue.
 */
type Fields = Record<string, string | number | null | undefined>

/** Written already: a fault passes through several hands on its way up. */
const written = new WeakSet<object>()

/** What went wrong, without the messages that can quote what was sent. */
function describe(cause: unknown): Fields {
  // An answer of the API is told by its status and its id, not by where it was read.
  if (cause === undefined || cause instanceof ApiError) return {}
  if (!(cause instanceof Error)) return { error: typeof cause }
  const { code, status, __isAuthError: auth } = cause as Error & Record<string, unknown>
  const reason = (cause.cause as { code?: unknown } | undefined)?.code ?? code
  return {
    error: cause.name,
    // A parser quotes the text it could not read, and the sign-in service may
    // quote an address.
    message:
      cause instanceof SyntaxError || auth
        ? undefined
        : // A header that cannot be sent is quoted, and it may be a token.
          cause.message.replace(/"[^]*"/g, '"…"'),
    code: typeof reason === 'string' ? reason : undefined,
    status: typeof status === 'number' ? status : undefined,
    // The first lines are the message again.
    stack: cause.stack
      ?.match(/^\s+at .+$/gm)
      ?.slice(0, 8)
      .join('\n')
  }
}

/** Writes one fault. Never throws: a log must not break the page it is about. */
export function logFault(event: string, fields: Fields, cause?: unknown): void {
  try {
    if (typeof cause === 'object' && cause !== null) written.add(cause)
    const line = { level: 'error', source: 'web', event, ...describe(cause), ...fields }
    process.stderr.write(`${JSON.stringify(line)}\n`)
  } catch {
    // Nowhere left to say it.
  }
}

/**
 * An answer that says no, rather than something that broke. A 4xx that is not
 * worded as our API words it came from something else, such as a proxy.
 */
export function isRefusal(cause: unknown): boolean {
  if (cause instanceof ApiError && cause.slug === 'unexpected') return false
  const status =
    cause instanceof ApiError ? cause.problem.status : (cause as { status?: unknown })?.status
  return typeof status === 'number' && status >= 400 && status < 500
}

/** `promise.catch(orElse(where, value))`: goes on with `value`, and writes the fault. */
export const orElse =
  <T>(where: string, value: T) =>
  (cause: unknown): T => {
    logCaught(where, cause)
    return value
  }

/**
 * For a `catch` that shows a message or goes on without something: writes the
 * fault, unless it is a refusal, was written by the API client, or is how
 * Next.js itself leaves a function (those carry a digest).
 */
export function logCaught(where: string, cause: unknown): void {
  if (typeof cause === 'object' && cause !== null && (written.has(cause) || 'digest' in cause)) {
    return
  }
  if (isRefusal(cause)) return
  const problem = cause instanceof ApiError ? cause.problem : null
  logFault(
    'failed',
    problem
      ? { where, status: problem.status, problem: problem.type, request_id: problem.instance }
      : { where },
    cause
  )
}
