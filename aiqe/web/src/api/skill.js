// api/skill.js — Skill 中心（后端 /api/skills/*）
//
// 所有接口都带 projectId：Skill 存在「当前项目工作空间」的 .aiqe/skills 下，
// 因此天然按项目隔离。
import { http } from './http.js'

export const skillApi = {
  /** 列表（当前项目下的所有 Skill） */
  async list(projectId) {
    const r = await http.get('/skills', { query: { projectId } })
    if (r.ok) return r.data
    throw new Error(r.message || '获取 Skill 列表失败')
  },

  /** 详情（正文 / 全文 / frontmatter） */
  async find(projectId, name) {
    const r = await http.get(`/skills/${encodeURIComponent(name)}`, { query: { projectId } })
    if (r.ok) return r.data
    return null
  },

  /** 保存（改说明 + 正文，写回 SKILL.md） */
  async update(projectId, name, data) {
    const r = await http.put(`/skills/${encodeURIComponent(name)}`, data, { query: { projectId } })
    if (r.ok) return { ok: true, skill: r.data }
    return { ok: false, message: r.message }
  },

  /** 新增 */
  async add(projectId, data) {
    const r = await http.post('/skills', data, { query: { projectId } })
    if (r.ok) return { ok: true, skill: r.data }
    return { ok: false, message: r.message }
  },

  /** 删除（整个 Skill 目录） */
  async remove(projectId, name) {
    const r = await http.del(`/skills/${encodeURIComponent(name)}`, { query: { projectId } })
    if (r.ok) return { ok: true, message: r.message }
    return { ok: false, message: r.message }
  },

  /** 上传技能包（zip） */
  async upload(projectId, file) {
    const fd = new FormData()
    fd.append('file', file)
    const r = await http.post('/skills/upload', fd, { query: { projectId } })
    if (r.ok) return { ok: true, skills: r.data, message: r.message }
    return { ok: false, message: r.message }
  }
}
