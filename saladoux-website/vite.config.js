import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig(({ isSsrBuild }) => ({
  plugins: [react()],
  build: isSsrBuild
    ? { outDir: 'dist/server' }
    : {
        outDir: 'dist/client',
        manifest: true,
        assetsInlineLimit: 0,
        // Kitchens often have an old iPad. The oldest ones still in use stop at iPadOS 15.
        target: ['chrome107', 'firefox115', 'safari15.4', 'ios15.4'],
        rolldownOptions: { input: ['src/entry-client.jsx', 'src/staff/main.jsx'] },
      },
  test: { include: ['tests/**/*.test.js'] },
}))
