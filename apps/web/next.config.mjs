import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import createNextIntlPlugin from 'next-intl/plugin'

const withNextIntl = createNextIntlPlugin('./src/i18n/request.ts')
const appRoot = dirname(fileURLToPath(import.meta.url))

// The `web` container serves the standalone bundle
// (design/p0-monorepo-and-ci.md §5). A local build uses the ordinary server,
// which serves the static assets from `.next` as well, so the two never drift.
const standalone = process.env.NEXT_STANDALONE === '1'

// The Playwright `webServer` starts `next dev` with `E2E_AUTH_BYPASS=1`, and
// that variable reaches no other server (apps/web/playwright.config.ts), so
// it gates this config to the E2E server alone. The dev-tools indicator is a
// floating overlay that sits INSIDE the full-page screenshots the visual
// suite takes, and its look depends on timing: idle it is the small "N"
// badge, but any console warning or error flips it to a red "1 Issue" badge.
// `devIndicators: false` hides the IDLE indicator only — per the Next docs a
// real error badge still appears — which is exactly why the hydration
// warnings the suite used to trigger are fixed at the source (the spec now
// waits for the HydrationMarker before it touches the DOM) instead of being
// hidden here. The committed baselines contain no indicator pixels (it never
// rendered into them), so hiding it does not shift a single baseline.
const e2eServer = process.env.E2E_AUTH_BYPASS === '1'

/** @type {import('next').NextConfig} */
const nextConfig = {
  ...(standalone
    ? {
        output: 'standalone',
        // Trace from the workspace root so the standalone bundle keeps the
        // monorepo layout that `apps/web/server.js` expects.
        outputFileTracingRoot: join(appRoot, '..', '..')
      }
    : {}),
  // The generated client ships TypeScript source, so Next compiles it with the
  // app rather than expecting a build step in the package.
  transpilePackages: ['@cute-little-spy/api-client'],
  poweredByHeader: false,
  reactStrictMode: true,
  // Pages get their policy in proxy.ts, which knows the addresses of the
  // environment. The map's worker is a file of its own, with a policy of its
  // own: it asks nobody for anything.
  headers: async () => [
    {
      source: '/:path*',
      headers: [{ key: 'X-Content-Type-Options', value: 'nosniff' }]
    },
    {
      source: '/_next/static/:path*',
      headers: [{ key: 'Content-Security-Policy', value: "connect-src 'self'" }]
    }
  ],
  ...(e2eServer ? { devIndicators: false } : {})
}

export default withNextIntl(nextConfig)
