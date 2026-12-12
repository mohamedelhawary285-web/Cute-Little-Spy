import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { defineConfig } from 'vitest/config'

const srcDir = join(dirname(fileURLToPath(import.meta.url)), 'src')

export default defineConfig({
  // The `@/` alias the application code is written against (tsconfig paths).
  // Without it the runner resolves nothing the components import.
  resolve: {
    alias: {
      '@': srcDir
    }
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.ts', 'src/**/*.test.tsx'],
    setupFiles: ['./src/test/setup.ts']
  }
})
