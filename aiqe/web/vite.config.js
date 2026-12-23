import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

// 代理配置：把 /api/* 转发到后端 FastAPI（后端默认 8000，可用 VITE_API_TARGET 覆盖）
// 多套环境并存时用 VITE_API_TARGET 指定目标后端，例如 http://127.0.0.1:8001
const API_TARGET = process.env.VITE_API_TARGET || 'http://127.0.0.1:8000'

// 开发时可单独预览评审接口。仅当预览服务支持上传原型图时启用，正式服务升级后优先使用正式服务。
async function supportsPrototypes(target) {
  try {
    const response = await fetch(new URL('/openapi.json', target), { signal: AbortSignal.timeout(1200) })
    const spec = await response.json()
    const route = spec.paths?.['/api/requirement-reviews/{project_id}/import']
    const schema = route?.post?.requestBody?.content?.['multipart/form-data']?.schema
    const body = schema?.$ref ? spec.components?.schemas?.[schema.$ref.split('/').pop()] : schema
    return Boolean(body?.properties?.prototypes)
  } catch {
    return false
  }
}

export default defineConfig(async ({ command, mode }) => {
  const proxy = {}
  if (command === 'serve' && mode === 'development') {
    const env = loadEnv(mode, process.cwd(), 'AIQE_')
    const preview = env.AIQE_REVIEW_TARGET
    const local = !process.env.VITE_API_TARGET || API_TARGET === env.AIQE_REVIEW_BASE
    if (local && preview && !(await supportsPrototypes(API_TARGET)) && await supportsPrototypes(preview)) {
      proxy['/api/requirement-reviews/'] = { target: preview, changeOrigin: true }
    }
  }
  return {
    plugins: [vue()],
    server: {
      port: 5173,
      host: '127.0.0.1',
      open: false,
      proxy: {
        ...proxy,
        '/api': { target: API_TARGET, changeOrigin: true }
      }
    },
    build: {
      target: 'es2018',
      outDir: 'dist',
      sourcemap: false
    }
  }
})

// prototype import preview target refreshed
