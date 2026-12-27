import { isIP } from 'node:net'

/**
 * The visitor's address behind our own web proxy (spec 002 T007, R2; FR-021b).
 *
 * The API's connecting address is the web server, so every visitor would share
 * one sign-in limit unless the web forwards the real address. We read ONLY the
 * header named by `CLIENT_ADDRESS_HEADER` -- the one the deployment's edge
 * overwrites -- and only send it together with `X-Web-Proxy-Secret`, which the
 * API checks in constant time. `X-Forwarded-For` and other visitor headers are
 * never read; without either setting no address is sent.
 */
const ADDRESS_HEADER = 'X-Client-Address'
const SECRET_HEADER = 'X-Web-Proxy-Secret'

/** The single valid IP address in the configured header, or null. */
export function visitorAddress(source: Headers): string | null {
  const configured = process.env.CLIENT_ADDRESS_HEADER?.trim()
  if (!configured) return null
  const raw = source.get(configured)?.trim()
  if (!raw || isIP(raw) === 0) return null
  return raw
}

/** Both proxy headers, or neither: a secret-less address is never forwarded. */
export function visitorHeaders(source: Headers): Record<string, string> {
  const secret = process.env.WEB_PROXY_SECRET
  const address = visitorAddress(source)
  if (!secret || !address) return {}
  return { [ADDRESS_HEADER]: address, [SECRET_HEADER]: secret }
}

/** The incoming request's proxy headers, for server components and actions. */
export async function requestVisitorHeaders(): Promise<Record<string, string>> {
  const { headers } = await import('next/headers')
  return visitorHeaders(await headers())
}
