import {
  ApiClient as GeneratedApiClient,
  ApiHttpError,
  type OperationId,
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

export type RequestOptions = {
  query?: Record<string, unknown>
  pathParams?: Record<string, unknown>
  body?: unknown
  headers?: Record<string, string>
}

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
      init?: RequestOptions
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
        return await client.call(operation, { ...init, headers })
      } catch (cause) {
        // 3. the typed error the UI branches on
        throw toApiError(cause)
      }
    }
  }
}

export type ApiClient = ReturnType<typeof createApiClient>
