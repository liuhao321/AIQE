/* api/environment.js — 测试环境 + 环境变量（Part4 新增）*/
import { http } from './http.js'

export const envApi = {
  list:   (projectId) => http.get('/environments', { query: { projectId } }),
  get:    (projectId, key) => http.get(`/environments/${key}`, { query: { projectId } }),
  create: (projectId, body) => http.post('/environments', body, { query: { projectId } }),
  update: (projectId, key, body) => http.put(`/environments/${key}`, body, { query: { projectId } }),
  remove: (projectId, key) => http.del(`/environments/${key}`, { query: { projectId } }),
  setDefault: (projectId, key) => http.post(`/environments/${key}/set-default`, undefined, { query: { projectId } }),
  toggle: (projectId, key) => http.post(`/environments/${key}/toggle`, undefined, { query: { projectId } }),
}

export const envVarApi = {
  list:   (projectId, env)            => http.get('/env-vars', { query: { projectId, env } }),
  create: (projectId, env, body)      => http.post('/env-vars', body, { query: { projectId, env } }),
  bulk:   (projectId, env, items)     => http.post('/env-vars/bulk', { items }, { query: { projectId, env } }),
  update: (projectId, env, key, body) => http.put(`/env-vars/${key}`, body, { query: { projectId, env } }),
  remove: (projectId, env, key)       => http.del(`/env-vars/${key}`, { query: { projectId, env } }),
  reload: (projectId, env)            => http.post('/env-vars/reload', undefined, { query: { projectId, env } }),
}
