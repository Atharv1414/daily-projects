import { fileURLToPath, URL } from 'node:url'

import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      // The rulebook and the generated fixtures live beside the API, not inside the
      // website: one copy, read by both halves.
      '@contract': fileURLToPath(new URL('../contract', import.meta.url)),
    },
  },
  server: { fs: { allow: ['..'] } },
  test: { environment: 'jsdom', setupFiles: './tests/setup.js', include: ['tests/**/*.test.{js,jsx}'] },
})
