// api/knowledge.js — 知识库（后端 /api/knowledge/*）
//
// 知识库根目录 = <当前项目工作空间>/AI-知识库/
// 所有接口都要带 projectId（顶栏切换的那个项目）。
import { http } from './http.js'

export const knowledgeApi = {
  /** 文件夹树（只含目录） */
  tree: (projectId) => http.get('/knowledge/tree', { query: { projectId } }),

  /** 当前目录下的条目：{ root, path, dirs[], files[] } */
  list: (projectId, path = '') => http.get('/knowledge/list', { query: { projectId, path } }),

  /** 全库搜索名称含关键字的文件夹和文件：{ keyword, dirs[], files[], total, truncated } */
  search: (projectId, keyword) => http.get('/knowledge/search', { query: { projectId, keyword } }),

  /** 新建文件夹（请求体用 snake_case） */
  mkdir: (projectId, { parent_path = '', folder_name = '' } = {}) =>
    http.post('/knowledge/mkdir', { parent_path, folder_name }, { query: { projectId } }),

  /** 上传文档（multipart）：files 为 File[] */
  upload: (projectId, { path = '', files = [], overwrite = false } = {}) => {
    const fd = new FormData()
    fd.append('path', path || '')
    fd.append('overwrite', overwrite ? 'true' : 'false')
    for (const f of files) fd.append('files', f, f.name)
    return http.post('/knowledge/upload', fd, { query: { projectId } })
  },

  /** 删除文件或空文件夹 */
  remove: (projectId, path) => http.del('/knowledge/entry', { query: { projectId, path } }),
}
