import type { Instrumentation } from 'next'

/**
 * Every fault that nobody caught on the web server. `digest` is the code the
 * error page shows. The route is written as a pattern, never the address: an
 * email link carries its secret there (see `src/lib/log.ts`).
 */
export const onRequestError: Instrumentation.onRequestError = async (cause, request, context) => {
  if (process.env.NEXT_RUNTIME === 'edge') return
  const { logFault } = await import('./src/lib/log')
  const digest =
    typeof cause === 'object' && cause !== null && 'digest' in cause ? String(cause.digest) : null
  logFault(
    'uncaught',
    { route: `${request.method} ${context.routePath}`, route_type: context.routeType, digest },
    cause
  )
}
