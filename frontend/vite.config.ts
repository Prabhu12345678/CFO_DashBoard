import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

const proxyTarget = process.env.VITE_PROXY_TARGET || 'http://localhost:8000'
const cubejsTarget = process.env.VITE_CUBEJS_PROXY_TARGET || 'http://localhost:4000'

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 3000,
    host: true,
    proxy: {
      '/api': {
        target: proxyTarget,
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ''),
      },
      '/cubejs': {
        target: cubejsTarget,
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/cubejs/, ''),
      },
    },
  },
})
