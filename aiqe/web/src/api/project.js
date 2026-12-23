// api/project.js — 项目管理（后端 /api/projects/*）
import { http } from './http.js'

export const projectApi = {
  /** 列表（只返回启用且未软删的）*/
  async list() {
    const r = await http.get('/projects')
    if (r.ok && Array.isArray(r.data)) return r.data
    throw new Error(r.message || '获取项目列表失败')
  },

  async ensureDefault() {
    const r = await http.post('/projects/ensure-default')
    if (!r.ok || !r.data?.id) throw new Error(r.message || '初始化默认项目失败')
    return r.data
  },

  /** 详情 */
  async find(id) {
    const r = await http.get(`/projects/${id}`)
    if (r.ok) return r.data
    return null
  },

  /** 新建 */
  async add(data) {
    const r = await http.post('/projects', data)
    if (r.ok) return { ok: true, project: r.data }
    return { ok: false, message: r.message }
  },

  setDefault: id => http.post('/projects/' + encodeURIComponent(id) + '/set-default'),

  /** 更新 */
  async update(id, data) {
    const r = await http.put(`/projects/${id}`, data)
    if (r.ok) return { ok: true, project: r.data }
    return { ok: false, message: r.message }
  },

  /** 删除（软删除）*/
  async remove(id) {
    const r = await http.del(`/projects/${id}`)
    if (r.ok) return { ok: true, message: r.message }
    return { ok: false, message: r.message }
  }
}
