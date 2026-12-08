/// <reference types="vitest/config" />
import path from 'node:path'
import { execSync } from 'node:child_process'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// Build stamp shown on the login page, so an old SPDS window / cached page is obvious at a glance.
const sha = (() => {
  try {
    return execSync('git rev-parse --short HEAD', { stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim()
  } catch {
    return 'nogit'
  }
})()
const BUILD = `${new Date().toISOString().slice(0, 16).replace('T', ' ')} · ${sha}`

// Phone mode (demo/spds_live.py --phone): the launcher sets SPDS_API_PROXY=http://127.0.0.1:<api_port>.
// Vite then proxies /api + /health to the API, so the phone only talks to the web port and the API stays
// on localhost. Unset (PC mode) -> no proxy, config as before.
const apiProxy = process.env.SPDS_API_PROXY

export default defineConfig(({ mode }) => ({
  define: {
    __BUILD__: JSON.stringify(BUILD),
    // `vite build --mode demo` (npm run build:demo) and phone mode: force same-origin API calls, overriding
    // VITE_API_URL from .env. Done here, not via .env.demo, because Tang/.gitignore ignores .env.* (and a
    // shell prefix like `VITE_API_URL= vite build` does not work under cmd on Windows).
    ...(mode === 'demo' || apiProxy ? { 'import.meta.env.VITE_API_URL': JSON.stringify('') } : {}),
  },
  ...(apiProxy
    ? {
        server: {
          proxy: {
            '/api': { target: apiProxy, changeOrigin: true },
            '/health': { target: apiProxy, changeOrigin: true },
          },
        },
      }
    : {}),
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': path.resolve(import.meta.dirname, './src') } },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test-setup.ts'],
  },
}))
