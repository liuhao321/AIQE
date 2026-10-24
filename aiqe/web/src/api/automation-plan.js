// api/automation-plan.js — AI-自动化测试计划（Part5 新增）
// 列表 + 文件读写（V1：先不做节点编辑）
import { http } from './http.js'

export const automationPlanApi = {
  /** 列出当前项目 AI-自动化测试计划 下所有计划（按 mtime 倒序） */
  list: (projectId) =>
    http.get('/automation-plans', { query: { projectId } }),

  /** 读单个计划的完整内容（含 flows / environment / strategy / notification） */
  detail: (projectId, id) =>
    http.get(`/automation-plans/${encodeURIComponent(id)}`, { query: { projectId } }),

  /** 新建空计划（仅 name + description，其他字段留空） */
  create: (projectId, body) =>
    http.post('/automation-plans', body, { query: { projectId } }),

  /** 基于已有计划复制一份（新 UUID + 名称追加 "-副本"） */
  duplicate: (projectId, id) =>
    http.post(`/automation-plans/${encodeURIComponent(id)}/duplicate`, undefined, { query: { projectId } }),

  /** 保存计划（编辑视图，V1：仅 name + description） */
  update: (projectId, id, body) =>
    http.put(`/automation-plans/${encodeURIComponent(id)}`, body, { query: { projectId } }),

  /** 删除计划（删除对应目录） */
  remove: (projectId, id) =>
    http.del(`/automation-plans/${encodeURIComponent(id)}`, { query: { projectId } }),

  // ============================================================
  // 立即执行 + 执行记录（V3）
  // ============================================================
  /** 启动一次执行（异步）：返回 runId */
  run: (projectId, id, body) =>
    http.post(`/automation-plans/${encodeURIComponent(id)}/run`, body, { query: { projectId } }),

  /** 列出某计划的执行记录（按开始时间倒序） */
  listRuns: (projectId, id) =>
    http.get(`/automation-plans/${encodeURIComponent(id)}/runs`, { query: { projectId } }),

  /** 单条执行记录详情（含每个 flow 的状态） */
  getRun: (projectId, id, runId) =>
    http.get(`/automation-plans/${encodeURIComponent(id)}/runs/${encodeURIComponent(runId)}`, { query: { projectId } }),

  /** 实时状态（运行中 or 已落盘） */
  getRunStatus: (projectId, id, runId) =>
    http.get(`/automation-plans/${encodeURIComponent(id)}/runs/${encodeURIComponent(runId)}/status`, { query: { projectId } }),

  /** 完整日志文件（text/plain） */
  getRunLog: (projectId, id, runId) =>
    http.get(`/automation-plans/${encodeURIComponent(id)}/runs/${encodeURIComponent(runId)}/log-file`, { query: { projectId }, responseType: 'text' }),

  /** 取消运行中的执行 */
  cancelRun: (projectId, id, runId) =>
    http.post(`/automation-plans/${encodeURIComponent(id)}/runs/${encodeURIComponent(runId)}/cancel`, undefined, { query: { projectId } }),

  /** SSE 实时日志流 URL（由前端 EventSource 直接连接） */
  streamUrl: (projectId, id, runId) => {
    const base = (typeof window !== 'undefined' && window.location && window.location.origin) || ''
    return `${base}/api/automation-plans/${encodeURIComponent(id)}/runs/${encodeURIComponent(runId)}/stream?projectId=${encodeURIComponent(projectId)}`
  },
}