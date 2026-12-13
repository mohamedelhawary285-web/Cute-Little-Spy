/**
 * Liveness probe for the `web` container. It sits outside the locale segment
 * so that `GET /healthz` answers directly instead of redirecting to
 * `/en/healthz`.
 */
export function GET() {
  return Response.json({ status: 'ok' })
}
