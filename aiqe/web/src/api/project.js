// api/project.js — 项目管理（后端 /api/projects/*）
import { http } from './http.js'

export const projectApi = {
  /** 列表（只返回启用且未软删的）*/
  async list() {
    const r = await http.get('/projects')
    if (r.ok) return r.data
    throw new Error(r.message || '获取项目列表失败')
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

/** 当前项目 id 持久化（localStorage）*/
const CURRENT_KEY = 'aiqe:current-project-id'
export function getCurrentProjectId() {
  return localStorage.getItem(CURRENT_KEY)
}
export function setCurrentProjectId(id) {
  if (id) localStorage.setItem(CURRENT_KEY, id)
  else localStorage.removeItem(CURRENT_KEY)
}
