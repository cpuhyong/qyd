import { defineConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'

const apiProxyTarget = process.env.VITE_DEV_API_PROXY || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [uni()],
  server: {
    host: process.env.VITE_DEV_HOST || '127.0.0.1',
    port: 5173,
    proxy: {
      '/api': {
        target: apiProxyTarget,
        changeOrigin: false,
      },
      '/healthz': {
        target: apiProxyTarget,
        changeOrigin: false,
      },
      '/readyz': {
        target: apiProxyTarget,
        changeOrigin: false,
      },
    },
  },
})
