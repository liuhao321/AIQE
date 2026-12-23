// api/collectTask.js — 后台采集任务（后端 /api/collect-tasks/*）
//
// 采集是**后台任务**：AI 把一批 URL 丢进队列就继续聊，任务在 worker 里跑。
// 这里给前端一张任务卡：看进度 + 随时终止。
import { http } from './http.js'

export const collectTaskApi = {
  /** 最近的任务 */
  async list(projectId, limit = 5) {
    const r = await http.get('/collect-tasks', { query: { projectId, limit } })
    if (r.ok) return r.data
    throw new Error(r.message || '获取采集任务失败')
  },

  /** 终止一个任务 */
  async stop(projectId, id) {
    const r = await http.post(
      `/collect-tasks/${encodeURIComponent(id)}/stop`,
      undefined,
      { query: { projectId } }
    )
    if (r.ok) return { ok: true, message: r.message }
    return { ok: false, message: r.message }
  }
}
