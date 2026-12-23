import { http } from './http.js'

export function casesFor(projectId, kind) {
  const path = '/case-center/' + kind
  const options = { query: { projectId } }
  return {
    propose: data => http.post(path + '/proposals', data, options),
    review: (id, data) => http.post(path + '/proposals/' + id, data, options),
    list: () => http.get(path, options),
    save: (id, data) => id ? http.put(path + '/' + encodeURIComponent(id), data, options) : http.post(path, data, options),
    plan: data => http.post(path + '/plan', data, options),
  }
}

export function caseImportApi(projectId) {
  const options = { query: { projectId } }
  return {
    async template() {
      const r = await http.get('/case-center/manual/template', { ...options, responseType: 'blob' })
      if (!r.ok) throw new Error(r.message || '下载模板失败')
      return r.data
    },
    async import(data) {
      const r = await http.post('/case-center/manual/import', data, options)
      if (!r.ok) throw new Error(r.message || '导入失败')
      return r.data
    },
  }
}

export function downloadFile(blob, name) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
