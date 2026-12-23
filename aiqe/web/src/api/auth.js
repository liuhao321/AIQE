// api/auth.js — 调用后端 /api/auth/*
import { http, setToken } from './http.js'

export const authApi = {
  /** 登录：成功后自动存 token，返回 user */
  async login({ username, password }) {
    const r = await http.post('/auth/login', { username, password })
    if (r.ok && r.data?.token) {
      setToken(r.data.token)
      return { ok: true, message: r.message, user: r.data.user }
    }
    return { ok: false, message: r.message || '登录失败' }
  },

  /** 注册 */
  async register({ username, password, confirm, name, phone }) {
    const r = await http.post('/auth/register', { username, password, confirm, name, phone })
    if (r.ok) return { ok: true, message: r.message, user: r.data }
    return { ok: false, message: r.message || '注册失败' }
  },

  /** 当前用户（后端 /me 需 token） */
  async me() {
    const r = await http.get('/auth/me')
    if (r.ok) return { ok: true, user: r.data }
    return { ok: false, message: r.message }
  },

  /** 登出（前端清 token 即可） */
  logout() {
    setToken(null)
  }
}
