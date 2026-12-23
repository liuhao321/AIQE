// 全局配置：API 后端地址
// 通过 Vite 代理（vite.config.js）转发到 FastAPI，避免 CORS 跨域
export const API_BASE = '/api'

export const TOKEN_KEY = 'aiqe:token'

// 用户信息持久化 key（stores/auth.js 同步使用），401 失效时需要一并清除
export const USER_KEY = 'aiqe:auth:user'
