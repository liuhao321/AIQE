// api/user.js — 调用后端 /api/users/*
import { http } from './http.js'

export const userApi = {
  /** 列表 */
  async list(params = {}) {
    const r = await http.get('/users', { query: params })
    if (r.ok) return r.data  // { rows, total, page, pageSize }
    throw new Error(r.message || '获取列表失败')
  },

  /** 详情 */
  async find(id) {
    const r = await http.get(`/users/${id}`)
    if (r.ok) return r.data
    return null
  },

  /** 新增 */
  async add(data) {
    const r = await http.post('/users', data)
    if (r.ok) return { ok: true, user: r.data }
    return { ok: false, message: r.message }
  },

  /** 更新 */
  async update(id, data) {
    const r = await http.put(`/users/${id}`, data)
    if (r.ok) return { ok: true, user: r.data }
    return { ok: false, message: r.message }
  },

  /** 删除 */
  async remove(id) {
    const r = await http.del(`/users/${id}`)
    if (r.ok) return { ok: true, message: r.message }
    return { ok: false, message: r.message }
  },

  /** 重置密码 */
  async resetPassword(id, newPwd) {
    const r = await http.post(`/users/${id}/reset-password`, { new_password: newPwd })
    if (r.ok) return { ok: true, message: r.message }
    return { ok: false, message: r.message }
  },

  /** 启停切换 */
  async toggleStatus(id) {
    const r = await http.post(`/users/${id}/toggle-status`)
    if (r.ok) return { ok: true, user: r.data }
    return { ok: false, message: r.message }
  },

  /** 角色列表 */
  async roles() {
    const r = await http.get('/users/roles')
    if (r.ok) return r.data
    return []
  }
}
