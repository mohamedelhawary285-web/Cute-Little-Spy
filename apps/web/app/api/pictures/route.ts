import type { StoreImage } from '@cute-little-spy/api-client'

import { ApiError, fallbackProblem, isProblemDetails } from '@/lib/api/errors'
import { sendForReview } from '@/lib/records/review'
import { getApi } from '@/lib/records/server'
import type { PictureAnswer } from '@/lib/records/types'
import { getServerApiContext } from '@/lib/auth/server'

/**
 * Passes one picture on to the API as the signed-in user (spec 015 T113).
 *
 * Not a server action: those hold at most 1 MB unless an experimental flag is
 * set, and D54 rules those out. The body is streamed through, so this server
 * never holds a picture. The API checks the size, the content and the role.
 */

const answer = (body: PictureAnswer, status = 200) => Response.json(body, { status })

/** A page on another site can post a form here with the user's cookies. */
function fromOurPages(request: Request): boolean {
  const site = request.headers.get('sec-fetch-site')
  if (site) return site === 'same-origin'
  const origin = request.headers.get('origin')
  const host = request.headers.get('x-forwarded-host') ?? request.headers.get('host')
  return Boolean(origin && host && URL.canParse(origin) && new URL(origin).host === host)
}

const CODES: Record<string, string> = {
  picture_too_large: 'tooLarge',
  picture_type_unsupported: 'type',
  forbidden: 'forbidden',
  not_found: 'gone',
  cross_tenant_reference: 'gone'
}

function codeFor(error: ApiError): string {
  if (error.slug !== 'validation_failed') return CODES[error.slug] ?? 'failed'
  const errors = Array.isArray(error.problem.errors) ? error.problem.errors : []
  const field = (errors[0] as { field?: unknown } | undefined)?.field
  return field === 'taken_on' ? 'day' : field === 'alt_text' ? 'text' : 'failed'
}

export async function POST(request: Request): Promise<Response> {
  if (!fromOurPages(request)) return answer({ code: 'forbidden' }, 403)
  const type = request.headers.get('content-type') ?? ''
  if (!type.startsWith('multipart/form-data') || !request.body) {
    return answer({ code: 'failed' }, 400)
  }
  const context = await getServerApiContext()
  const token = await context?.getAccessToken()
  const api = await getApi()
  if (!token || !api) return answer({ code: 'signedOut' }, 401)

  const length = request.headers.get('content-length')
  let picture: StoreImage
  try {
    const reply = await fetch(
      new URL('/store-images/upload', process.env.API_BASE_URL ?? 'http://localhost:8000'),
      {
        method: 'POST',
        headers: {
          'content-type': type,
          ...(length ? { 'content-length': length } : {}),
          authorization: `Bearer ${token}`,
          ...(api.tenantId ? { 'x-tenant-id': api.tenantId } : {})
        },
        body: request.body,
        duplex: 'half'
      } as RequestInit
    )
    const body: unknown = await reply.json().catch(() => null)
    if (!reply.ok) {
      throw new ApiError(isProblemDetails(body) ? body : fallbackProblem(reply.status))
    }
    picture = body as StoreImage
  } catch (cause) {
    // Without an answer it may have been added, so never "try again".
    if (!(cause instanceof ApiError)) return answer({ code: 'unknown' }, 502)
    return answer({ code: codeFor(cause) }, cause.problem.status)
  }
  const sent = await sendForReview(api.client, 'store-images', picture)
  return answer({ id: picture.id, sent }, 201)
}
