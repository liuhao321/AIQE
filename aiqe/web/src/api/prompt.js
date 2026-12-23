// api/prompt.js — 提示词中心（后端 /api/prompts/*）
import { http } from './http.js'

export const promptApi = {
  /** 列表 */
  async list() {
    const r = await http.get('/prompts')
    if (r.ok) return r.data
    throw new Error(r.message || '获取提示词列表失败')
  },

  /** 详情 */
  async find(id) {
    const r = await http.get(`/prompts/${id}`)
    if (r.ok) return r.data
    return null
  },

  /** 新增 */
  async add(data) {
    const r = await http.post('/prompts', data)
    if (r.ok) return { ok: true, prompt: r.data }
    return { ok: false, message: r.message }
  },

  /** 编辑 */
  async update(id, data) {
    const r = await http.put(`/prompts/${id}`, data)
    if (r.ok) return { ok: true, prompt: r.data }
    return { ok: false, message: r.message }
  },

  /** 删除 */
  async remove(id) {
    const r = await http.del(`/prompts/${id}`)
    if (r.ok) return { ok: true, message: r.message }
    return { ok: false, message: r.message }
  }
}
