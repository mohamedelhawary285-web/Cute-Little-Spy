import {
  ApiClient as GeneratedApiClient,
  ApiHttpError,
  type OperationId,
  type OperationInit,
  type Operations
} from '@cute-little-spy/api-client'

import { ApiError, fallbackProblem, isProblemDetails } from './errors'

/**
 * The three concerns this layer owns, and nothing else
 * (design/p0-auth-and-contract.md §7):
 *
 *   1. attach the caller's access token
 *   2. attach the active tenant
 *   3. turn `application/problem+json` into a typed error
 *
 * The request itself belongs to `packages/api-client`, which is GENERATED
 * from the frozen OpenAPI document and never hand-edited. Nothing about the
 * transport is allowed to spread into components.
 */
export type ApiClientConfig = {
  baseUrl: string
  getAccessToken: () => string | null | Promise<string | null>
  getTenantId: () => string | null
  fetch?: typeof globalThis.fetch
}

/**
 * The request arguments of one operation, taken from the generated client
 * rather than restated here. A query parameter the contract does not declare
 * is a compile error at the call site, not a value the API silently ignores.
 */
export type RequestOptions<K extends OperationId> = OperationInit<K>

/** A non-problem body is still an answer; it becomes the fallback problem. */
export function toApiError(cause: unknown): Error {
  if (cause instanceof ApiError) return cause
  if (cause instanceof ApiHttpError) {
    return new ApiError(isProblemDetails(cause.body) ? cause.body : fallbackProblem(cause.status))
  }
  return cause instanceof Error ? cause : new Error('The request could not be completed.')
}

export function createApiClient(config: ApiClientConfig) {
  const client = new GeneratedApiClient({ baseUrl: config.baseUrl, fetch: config.fetch })

  return {
    async call<K extends OperationId>(
      operation: K,
      init?: RequestOptions<K>
    ): Promise<Operations[K]['response']> {
      const headers: Record<string, string> = { ...init?.headers }

      // 1. the access token
      const accessToken = await config.getAccessToken()
      if (accessToken) {
        headers.Authorization = `Bearer ${accessToken}`
      }

      // 2. the active tenant. It is never inferred: a request that names no
      // tenant sends no header, and the API answers 400 rather than guessing.
      const tenantId = config.getTenantId()
      if (tenantId) {
        headers['X-Tenant-Id'] = tenantId
      }

      try {
        // The cast is the price of a GENERIC operation: TypeScript cannot
        // prove that a spread of `OperationInit<K>` plus a headers record is
        // still an `OperationInit<K>` while K is unresolved, even though the
        // spread preserves every contract-typed field and `headers` is a
        // field the type already allows. The alternative — restating the
        // request shape here — is what this file used to do, and it is the
        // duplication the generated client exists to remove.
        const requestInit = { ...init, headers } as OperationInit<K>
        return await client.call(operation, requestInit)
      } catch (cause) {
        // 3. the typed error the UI branches on
        throw toApiError(cause)
      }
    }
  }
}

export type ApiClient = ReturnType<typeof createApiClient>
