import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 开发模式：5173 → /api 代理到 8000；
// 生产模式：npm run build 后由后端静态托管（单端口，局域网可访问）。
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } },
  },
})
