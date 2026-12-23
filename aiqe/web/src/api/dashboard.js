// api/dashboard.js — 全局数据报表中心（后端 /api/dashboard-stats/*）
import { http } from './http.js'

/**
 * 获取项目的全局统计 + 图表数据
 * @param {string} projectId
 * @returns {Promise<object|null>} 失败返回 null
 */
export const dashboardApi = {
  async getStats(projectId) {
    if (!projectId) return null
    const r = await http.get(`/dashboard-stats/${projectId}`)
    return r.ok ? r.data : null
  },
}