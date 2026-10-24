// api/automation-flow.js — AI-自动化流程编排（Part5 新增）
// 列表 + 文件读写 + 编辑视图（保存接口）
import { http } from './http.js'

export const automationFlowApi = {
  /** 列目录里所有编排（按 mtime 倒序） */
  list: (projectId) =>
    http.get('/automation-flows', { query: { projectId } }),

  /** 读单个 yaml 的完整内容 */
  detail: (projectId, id) =>
    http.get(`/automation-flows/${id}`, { query: { projectId } }),

  /** 新建空编排（仅 name + description） */
  create: (projectId, body) =>
    http.post('/automation-flows', body, { query: { projectId } }),

  /** 基于已有编排复制一份（新 UUID + 名称追加 "-副本"） */
  duplicate: (projectId, id) =>
    http.post(`/automation-flows/${encodeURIComponent(id)}/duplicate`, undefined, { query: { projectId } }),

  /** 保存编排（编辑视图）：改 name / description / case_flows，写回 yaml 文件 */
  update: (projectId, id, body) =>
    http.put(`/automation-flows/${encodeURIComponent(id)}`, body, { query: { projectId } }),

  /** 删除编排（unlink yaml 文件） */
  remove: (projectId, id) =>
    http.del(`/automation-flows/${encodeURIComponent(id)}`, { query: { projectId } }),
}
