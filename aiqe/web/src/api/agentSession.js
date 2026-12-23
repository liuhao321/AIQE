// api/agentSession.js — 智能体会话记录（后端 /api/agent-sessions/*）
//
// 会话记录描述「一次对话的上下文」：关联哪个智能体、什么会话类型、
// 在哪个工作空间目录跑、什么状态。
// 后端契约见 aiqe/backend/app/modules/agent_sessions/SPEC.md。
import { http } from './http.js'

export const agentSessionApi = {
  /** 列表（按项目 / 智能体 / 状态过滤；留空 = 不过滤） */
  async list({ projectId, agentId, status, limit } = {}) {
    const r = await http.get('/agent-sessions', {
      query: { projectId, agentId, status, limit },
    })
    if (r.ok) return r.data
    throw new Error(r.message || '获取会话列表失败')
  },

  /** 新建会话（定下智能体 / 类型 / 工作空间）
   *
   * 传 `acpSessionId` = 把「已经在聊的一段对话」登记成会话记录（上下文不断）。
   * 请求体字段用 snake_case（平台约定），响应才是 camelCase。
   */
  async create({ projectId, agentId = '', sessionType = '', title = '', acpSessionId = '' } = {}) {
    const r = await http.post(
      '/agent-sessions',
      {
        agent_id: agentId,
        session_type: sessionType,
        title,
        acp_session_id: acpSessionId,
      },
      { query: { projectId } },
    )
    if (r.ok) return r.data
    throw new Error(r.message || '创建会话失败')
  },

  /** 详情 */
  async find(id) {
    const r = await http.get(`/agent-sessions/${encodeURIComponent(id)}`)
    if (r.ok) return r.data
    throw new Error(r.message || '获取会话详情失败')
  },

  /** 会话里的消息（恢复历史对话用） */
  async messages(id) {
    const r = await http.get(`/agent-sessions/${encodeURIComponent(id)}/messages`)
    if (r.ok) return r.data
    throw new Error(r.message || '获取会话消息失败')
  },

  /** 停止 / 取消会话 */
  async stop(id, reason = '用户停止') {
    const r = await http.post(
      `/agent-sessions/${encodeURIComponent(id)}/stop`,
      { reason },
    )
    if (r.ok) return r.data
    throw new Error(r.message || '停止会话失败')
  },

  /** 删除会话（后端会连同对话上下文一起删） */
  async remove(id) {
    const r = await http.del(`/agent-sessions/${encodeURIComponent(id)}`)
    if (r.ok) return true
    throw new Error(r.message || '删除会话失败')
  },
}
