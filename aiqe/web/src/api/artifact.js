// api/artifact.js — 产物中心（对象存储 + 下载链接）
import { http } from './http.js'

export const artifactApi = {
  /** 基础设施连通情况（redis / rabbitmq / minio） */
  async infraHealth() {
    const r = await http.get('/artifacts/infra/health')
    if (r.ok) return r.data
    return null
  },

  /** 产物列表 */
  async list(projectId, limit = 50) {
    const r = await http.get('/artifacts', { query: { projectId, limit } })
    if (r.ok) return r.data
    throw new Error(r.message || '获取产物列表失败')
  },

  /** 上传一个工作空间内的文件，返回下载链接 */
  async upload(projectId, path) {
    const r = await http.post('/artifacts/upload', undefined, { query: { projectId, path } })
    if (r.ok) return r.data
    throw new Error(r.message || '上传失败')
  },

  /** 取新鲜下载链接 */
  async link(projectId, id) {
    const r = await http.get(`/artifacts/${encodeURIComponent(id)}/link`, { query: { projectId } })
    if (r.ok) return r.data
    throw new Error(r.message || '获取下载链接失败')
  }
}
