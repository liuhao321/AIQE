// api/workspace.js — 工作空间（后端 /api/workspaces/*）
import { http } from './http.js'

export const workspaceApi = {
  /** 工作空间根目录（来自全局配置） */
  async getRoot() {
    const r = await http.get('/workspaces/root')
    if (r.ok) return r.data.root
    return null
  },

  /** 预置目录模板列表 */
  async getPresets() {
    const r = await http.get('/workspaces/presets')
    if (r.ok) return r.data.presets
    return []
  },

  /** 扫描项目工作空间（1 级 + 2 级目录） */
  async scan(projectId) {
    const r = await http.get(`/workspaces/${projectId}/scan`)
    if (r.ok) return r.data
    return { workspacePath: '', exists: false, firstLevel: [] }
  },

  /** 手动初始化/补齐预置目录 */
  async init(projectId) {
    const r = await http.post(`/workspaces/${projectId}/init`)
    if (r.ok) return { ok: true, ...r.data }
    return { ok: false, message: r.message }
  },

  /**
   * 递归文件树（GET /api/workspaces/{pid}/tree）
   * @param {string} projectId
   * @param {object} options { path?: string, depth?: number }
   */
  async tree(projectId, { path = '', depth = 10 } = {}) {
    const r = await http.get(`/workspaces/${projectId}/tree`, {
      query: { path, depth }
    })
    if (r.ok) return r.data
    return { workspacePath: '', path: '', nodes: [] }
  },

  /**
   * 读文件（GET /api/workspaces/{pid}/file）
   * @param {string} projectId
   * @param {string} path 相对工作空间的路径
   */
  async readFile(projectId, path) {
    const r = await http.get(`/workspaces/${projectId}/file`, {
      query: { path }
    })
    if (r.ok) return { ok: true, file: r.data }
    return { ok: false, message: r.message }
  },

  // ============================================================
  // 文件夹 / 文件 CRUD
  // ============================================================

  /** 新建文件夹 */
  async mkdir(projectId, { parentPath = '', name } = {}) {
    const r = await http.post(`/workspaces/${projectId}/mkdir`, { parentPath, name })
    return r.ok ? { ok: true, item: r.data } : { ok: false, message: r.message }
  },

  /** 新建文件（无扩展名自动补 .md） */
  async createFile(projectId, { parentPath = '', name, content } = {}) {
    const r = await http.post(`/workspaces/${projectId}/file`, { parentPath, name, content })
    return r.ok ? { ok: true, item: r.data } : { ok: false, message: r.message }
  },

  /** 重命名 */
  async rename(projectId, { path, newName }) {
    const r = await http.post(`/workspaces/${projectId}/rename`, { path, newName })
    return r.ok ? { ok: true, item: r.data } : { ok: false, message: r.message }
  },

  /** 移动 */
  async move(projectId, { path, targetDir }) {
    const r = await http.post(`/workspaces/${projectId}/move`, { path, targetDir })
    return r.ok ? { ok: true, item: r.data } : { ok: false, message: r.message }
  },

  /** 删除（dir/file） */
  async delete(projectId, path) {
    const r = await http.del(`/workspaces/${projectId}/item`, { query: { path } })
    return r.ok ? { ok: true, item: r.data } : { ok: false, message: r.message }
  },

  /** 保存文本文件 */
  async saveFile(projectId, { path, content, digest }) {
    const r = await http.put(`/workspaces/${projectId}/file`, { path, content, digest })
    return r.ok ? { ok: true, item: r.data } : { ok: false, message: r.message }
  },

  /**
   * 上传文件（multipart）。files: File[]，overwrite: boolean
   */
  async upload(projectId, { parentPath = '', files, overwrite = false } = {}) {
    const fd = new FormData()
    fd.append('parentPath', parentPath || '')
    fd.append('overwrite', overwrite ? 'true' : 'false')
    for (const f of files) fd.append('files', f, f.name)
    const r = await http.post(`/workspaces/${projectId}/upload`, fd)
    return r.ok ? { ok: true, ...r.data } : { ok: false, message: r.message }
  },

  /**
   * 下载文件或目录（直接返回 Blob + 自动解析文件名）。
   * 调用方拿到 Blob 后通过 `triggerBrowserDownload(blob, filename)` 触发下载。
   */
  async download(projectId, path) {
    const r = await http.get(`/workspaces/${projectId}/download`, {
      query: { path },
      responseType: 'blob',
    })
    if (!r.ok) return { ok: false, message: r.message, blob: null }
    // 从 content-disposition 头解析 filename*
    let filename = ''
    const cd = r.headers?.['content-disposition'] || ''
    const m = cd.match(/filename\*\s*=\s*UTF-8''([^;]+)/i)
    if (m) filename = decodeURIComponent(m[1])
    if (!filename) {
      // fallback: 取 path 末段
      const seg = path.split('/').filter(Boolean).pop() || 'download'
      filename = seg
    }
    return { ok: true, blob: r.data, filename }
  },
}

/**
 * 在浏览器里触发 Blob 下载
 * @param {Blob} blob
 * @param {string} filename
 */
export function triggerBrowserDownload(blob, filename) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  // 稍后释放，避免大文件下载未完成前被 revoke
  setTimeout(() => URL.revokeObjectURL(url), 4000)
}

/** 把 File 列表转为 [{name, size}] 摘要（用于显示待上传清单） */
export function summarizeFiles(files) {
  return Array.from(files || []).map((f) => ({
    name: f.name,
    size: f.size,
  }))
}
