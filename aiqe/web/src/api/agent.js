// api/agent.js — 智能体中心（后端 /api/agents/*）
//
// 智能体配置存在数据库表 agent_configs 里，按 projectId 隔离（一个项目一套智能体）。
// 每个智能体在项目工作空间下还有独立目录 .aiqe/agents/agent_<时间戳>/，
// 目录的相对路径记在 workspace_path 字段里。
import { http } from './http.js'

export const agentApi = {
  /** 列表（当前项目下的所有智能体） */
  async list(projectId) {
    const r = await http.get('/agents', { query: { projectId } })
    if (r.ok) return r.data
    throw new Error(r.message || '获取智能体列表失败')
  },

  /** 详情（编辑弹窗回显用） */
  async find(projectId, id) {
    const r = await http.get(`/agents/${encodeURIComponent(id)}`, { query: { projectId } })
    if (r.ok) return r.data
    throw new Error(r.message || '获取智能体详情失败')
  },

  /** 新增（后端会建工作空间目录 + 插数据库记录） */
  async add(projectId, data) {
    const r = await http.post('/agents', data, { query: { projectId } })
    if (r.ok) return { ok: true, agent: r.data, message: r.message }
    return { ok: false, message: r.message }
  },

  /** 保存（只改名称 / 说明 / 系统提示词） */
  async update(projectId, id, data) {
    const r = await http.put(`/agents/${encodeURIComponent(id)}`, data, { query: { projectId } })
    if (r.ok) return { ok: true, agent: r.data, message: r.message }
    return { ok: false, message: r.message }
  },

  /** 删除（后端会删工作空间目录 + 数据库记录） */
  async remove(projectId, id) {
    const r = await http.del(`/agents/${encodeURIComponent(id)}`, { query: { projectId } })
    if (r.ok) return { ok: true, message: r.message }
    return { ok: false, message: r.message }
  }
}
