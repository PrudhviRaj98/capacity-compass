/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// In development the API runs on :8000 and the app on :5173. Proxying /api
// keeps the frontend origin-relative, so the same build works locally and in
// production without a base-URL switch baked into the bundle.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/health': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
  // `vite preview` serves the production build; proxying here too means the
  // built artifact can be smoke-tested against a real API before deploying.
  preview: {
    port: 4173,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/health': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
  build: {
    outDir: 'dist',
    // Production source maps expose implementation details without helping
    // this small public app's operations; local dev keeps full source mapping.
    sourcemap: false,
    rollupOptions: {
      output: {
        // Recharts pulls in d3 and is by far the largest dependency. Splitting
        // it out means an application change ships a small chunk instead of
        // invalidating half a megabyte of unchanged vendor code.
        manualChunks: {
          charts: ['recharts'],
          react: ['react', 'react-dom', 'react-router-dom'],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    // Tailwind classes carry no behavior, so skipping CSS transformation
    // keeps the suite fast without weakening any assertion.
    css: false,
  },
})
