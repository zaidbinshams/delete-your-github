import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // Always use 5173: the backend only accepts browser calls from known origins.
  server: { port: 5173, strictPort: true },
  test: { environment: 'jsdom' },
})
