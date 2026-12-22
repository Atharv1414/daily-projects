import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig(({ isSsrBuild }) => ({
  plugins: [react()],
  build: isSsrBuild
    ? { outDir: 'dist/server' }
    : { outDir: 'dist/client', manifest: true, assetsInlineLimit: 0, rolldownOptions: { input: ['src/entry-client.jsx', 'src/staff/main.jsx'] } },
  test: { include: ['tests/**/*.test.js'] },
}))
