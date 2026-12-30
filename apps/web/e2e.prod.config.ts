import { web } from '@e2e-dev/web'
import type { E2EConfig } from 'e2e'

import base from './e2e.config'

/**
 * The same AI agent on the PRODUCTION build with the real API, real sign-in and
 * the local database (tests-prod/*.e2e.ts). Start it with `pnpm e2e:prod:agent`
 * from the repository root: `scripts/prod_signin_e2e.mjs` starts the API, builds
 * the app and refuses a hosted project.
 */
const PORT = '3200'

export default {
  ...base,
  tests: ['tests-prod/**/*.e2e.ts'],
  output: '.e2e/prod',
  // Every person comes from this one computer, and the tests share its limits.
  workers: 1,
  timeout: 240_000,
  targets: [
    {
      engine: web(),
      app: {
        url: `http://localhost:${PORT}`,
        command: {
          executable: 'node',
          args: ['node_modules/next/dist/bin/next', 'start', '-p', PORT],
          startupTimeout: 120_000,
          log: '.e2e/prod/logs/app.log'
        }
      }
    }
  ]
} satisfies E2EConfig
