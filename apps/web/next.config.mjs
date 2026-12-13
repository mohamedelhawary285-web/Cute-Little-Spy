import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import createNextIntlPlugin from 'next-intl/plugin'

const withNextIntl = createNextIntlPlugin('./src/i18n/request.ts')
const appRoot = dirname(fileURLToPath(import.meta.url))

// The `web` container serves the standalone bundle
// (design/p0-monorepo-and-ci.md §5). A local build uses the ordinary server,
// which serves the static assets from `.next` as well, so the two never drift.
const standalone = process.env.NEXT_STANDALONE === '1'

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
  reactStrictMode: true
}

export default withNextIntl(nextConfig)
