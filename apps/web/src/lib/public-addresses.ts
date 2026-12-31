/**
 * The addresses a page may load from besides this app (spec 015 V26). Read
 * when the server runs, not when it is built, so one image serves every
 * environment: Next.js writes `process.env.NEXT_PUBLIC_X` into the build, but
 * not a value read through another name.
 */
const env = () => process.env

/** The street map file of ADR 0016, or null for a map without streets. */
export function mapTilesUrl(): string | null {
  return env().NEXT_PUBLIC_MAP_TILES_URL?.trim() || null
}

function originOf(address: string | null | undefined): string {
  if (!address) return ''
  // A mistyped address must not take every page down; it is just not allowed.
  return URL.canParse(address) ? new URL(address).origin : ''
}

/**
 * The page's Content-Security-Policy: the street map file, the signed
 * addresses of pictures, and nobody else's. Scripts and styles are not limited
 * here; that needs a nonce on every page and is a decision of its own.
 */
export function contentPolicy(): string {
  return [
    `connect-src 'self' ${originOf(mapTilesUrl())}`,
    `img-src 'self' data: blob: ${originOf(env().NEXT_PUBLIC_SUPABASE_URL)}`,
    "font-src 'self'",
    "worker-src 'self' blob:",
    // No other site may show the app in a frame and have its buttons pressed.
    "frame-ancestors 'none'"
  ]
    .map((rule) => rule.trim())
    .join('; ')
}
