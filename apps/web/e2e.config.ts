import { claudeCode } from '@e2e-dev/acp'
import { web } from '@e2e-dev/web'
import type { E2EConfig } from 'e2e'

/**
 * Tests with an AI agent (tests/*.e2e.ts, `pnpm test:e2e`). The exact browser
 * tests stay in e2e/ with Playwright (`pnpm e2e`).
 */
const PORT = '3200'

export default {
  // Runs on the Claude Code login of this computer: sign in once with `claude`.
  agents: {
    default: {
      executor: claudeCode({
        model: 'sonnet',
        system: 'You are a thorough QA agent. Verify every outcome.'
      })
    }
  },
  targets: [
    {
      engine: web(),
      app: {
        url: `http://localhost:${PORT}`,
        // Always the development server, also in CI: a production build refuses
        // the test sign-in. Never a server that is already there, because that
        // one may show real data.
        command: {
          executable: 'node',
          args: ['tests/app-server.mjs', PORT],
          startupTimeout: 180_000,
          log: '.e2e/logs/app.log'
        }
      }
    }
  ]
} satisfies E2EConfig
