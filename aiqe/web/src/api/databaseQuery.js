import { http } from './http.js'

export function databaseFor(projectId, env, driver) {
  const path = '/database-query/'
  const query = { projectId, env, driver }
  return {
    status: () => http.get(path + 'config', { query }),
    catalog: table => http.get(path + 'catalog', { query: { ...query, table } }),
    preview: data => http.post(path + 'preview', data, { query: { driver } }),
    select: data => http.post(path + 'select', data, { query }),
  }
}
