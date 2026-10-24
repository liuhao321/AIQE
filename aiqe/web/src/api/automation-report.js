// api/automation-report.js — AI-自动化测试报告（Part5 新增）
// 读取 AI-自动化测试报告/ 下的目录结构（计划 + 执行）
import { http } from './http.js'

export const automationReportApi = {
  /** 列出所有测试计划（含汇总：执行次数、通过率、失败率） */
  listPlans: (projectId) =>
    http.get('/automation-reports/plans', { query: { projectId } }),

  /** 单个计划详情（汇总 + 执行列表） */
  getPlan: (projectId, planId) =>
    http.get(
      `/automation-reports/plans/${encodeURIComponent(planId)}`,
      { query: { projectId } },
    ),

  /** 单个计划的执行列表（仅摘要，不含用例明细） */
  listExecutions: (projectId, planId) =>
    http.get(
      `/automation-reports/plans/${encodeURIComponent(planId)}/executions`,
      { query: { projectId } },
    ),

  /** 单次执行详情（含用例明细） */
  getExecution: (projectId, planId, execId) =>
    http.get(
      `/automation-reports/executions/${encodeURIComponent(planId)}/${encodeURIComponent(execId)}`,
      { query: { projectId } },
    ),

  /** 自封装 HTML 报告数据 */
  getCustomReport: (projectId, planId, execId) =>
    http.get(
      `/automation-reports/executions/${encodeURIComponent(planId)}/${encodeURIComponent(execId)}/custom-report`,
      { query: { projectId } },
    ),

  /** 删除一次执行（删目录） */
  removeExecution: (projectId, planId, execId) =>
    http.del(
      `/automation-reports/executions/${encodeURIComponent(planId)}/${encodeURIComponent(execId)}`,
      { query: { projectId } },
    ),

  /** 下载一次执行（返回 Blob + 文件名） */
  downloadExecution: async (projectId, planId, execId) => {
    const resp = await http.get(
      `/automation-reports/executions/${encodeURIComponent(planId)}/${encodeURIComponent(execId)}/download`,
      { query: { projectId }, responseType: 'blob' },
    )
    if (!resp.ok) return resp

    // 从 Content-Disposition 提取文件名（兜底自己拼）
    let filename = `report-${planId}-${execId}.zip`
    const cd = resp.headers?.['content-disposition'] || ''
    const m = cd.match(/filename\*?=(?:UTF-8'')?["']?([^"';]+)/i)
    if (m) filename = decodeURIComponent(m[1])

    return { ok: true, data: { blob: resp.data, filename } }
  },
}
