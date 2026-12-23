// api/mcp.js — MCP 中心（后端 /api/mcps/*）
//
// 所有接口都带 projectId：MCP 存在「当前项目工作空间」的 .aiqe/mcp 下，
// 因此天然按项目隔离。
import { http } from './http.js'

export const mcpApi = {
  /** 列表（当前项目下的所有 MCP） */
  async list(projectId) {
    const r = await http.get('/mcps', { query: { projectId } })
    if (r.ok) return r.data
    throw new Error(r.message || '获取 MCP 列表失败')
  },

  /** 详情（完整配置，详情页回显用） */
  async find(projectId, name) {
    const r = await http.get(`/mcps/${encodeURIComponent(name)}`, { query: { projectId } })
    if (r.ok) return r.data
    throw new Error(r.message || '获取 MCP 配置失败')
  },

  /** 统计（总数 + 按类型分布） */
  async stats(projectId) {
    const r = await http.get('/mcps/stats', { query: { projectId } })
    if (r.ok) return r.data
    throw new Error(r.message || '获取 MCP 统计失败')
  },

  /** 保存（写回 JSON 文件；改名时配置文件跟着改名） */
  async update(projectId, name, data) {
    const r = await http.put(`/mcps/${encodeURIComponent(name)}`, data, { query: { projectId } })
    if (r.ok) return { ok: true, mcp: r.data, message: r.message }
    return { ok: false, message: r.message }
  },

  /** 新增（mode: 'form' 表单 | 'json' JSON 文本） */
  async add(projectId, data) {
    const r = await http.post('/mcps', data, { query: { projectId } })
    if (r.ok) return { ok: true, mcp: r.data, message: r.message }
    return { ok: false, message: r.message }
  },

  /** 删除（删掉对应的 JSON 配置文件） */
  async remove(projectId, name) {
    const r = await http.del(`/mcps/${encodeURIComponent(name)}`, { query: { projectId } })
    if (r.ok) return { ok: true, message: r.message }
    return { ok: false, message: r.message }
  }
}

/** 新增弹窗里 JSON 模式的默认示例 */
export const MCP_JSON_EXAMPLE = `{
  "mcpServers": {
    "example-server": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-server-example"
      ]
    }
  }
}`
