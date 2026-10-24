import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 代理配置：把 /api/* 转发到后端 FastAPI（Part5 backend 默认 8000，可被 VITE_API_TARGET 覆盖）
// Part3=8001 / Part4=8002 / Part5=8000，并存时各 Part 用对应端口
const API_TARGET = process.env.VITE_API_TARGET || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    host: '127.0.0.1',
    open: false,
    proxy: {
      '/api': {
        target: API_TARGET,
        changeOrigin: true
      }
    }
  },
  build: {
    target: 'es2018',
    outDir: 'dist',
    sourcemap: false
  }
})
