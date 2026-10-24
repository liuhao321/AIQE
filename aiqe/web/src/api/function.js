/* api/function.js — AI-动态函数管理（Part4 新增）*/
import { http } from './http.js'

export const funcTypeApi = {
  list:    (projectId) => http.get('/functions/types', { query: { projectId } }),
  create:  (projectId, body) => http.post('/functions/types', body, { query: { projectId } }),
  rename:  (projectId, typeName, body) => http.put(`/functions/types/${encodeURIComponent(typeName)}`, body, { query: { projectId } }),
  remove:  (projectId, typeName) => http.del(`/functions/types/${encodeURIComponent(typeName)}`, { query: { projectId } }),
}

export const functionApi = {
  list:     (projectId, params = {}) => http.get('/functions', { query: { projectId, ...params } }),
  detail:   (projectId, code, type) => http.get(`/functions/${encodeURIComponent(code)}`, { query: { projectId, type } }),
  create:   (projectId, body) => http.post('/functions', body, { query: { projectId } }),
  update:   (projectId, code, type, body) => http.put(`/functions/${encodeURIComponent(code)}`, body, { query: { projectId, type } }),
  remove:   (projectId, code, type) => http.del(`/functions/${encodeURIComponent(code)}`, { query: { projectId, type } }),
  toggle:   (projectId, code, type) => http.post(`/functions/${encodeURIComponent(code)}/toggle`, undefined, { query: { projectId, type } }),
  test:     (projectId, code, type, body) => http.post(`/functions/${encodeURIComponent(code)}/test`, body, { query: { projectId, type } }),
  execute:  (projectId, code, type, envKey, body) => http.post(`/functions/${encodeURIComponent(code)}/execute`, body, { query: { projectId, type, envKey } }),
}
