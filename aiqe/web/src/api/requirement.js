import { http } from './http.js'

export const requirementApi = {
  coverage: projectId => http.get('/case-center/coverage/summary', { query: { projectId } }),
  list: projectId => http.get('/requirements', { query: { projectId } }),
  create: (projectId, data) => http.post('/requirements', data, { query: { projectId } }),
  update: (projectId, id, data) => http.put('/requirements/' + encodeURIComponent(id), data, { query: { projectId } }),
  tree: projectId => http.get('/requirement-tree', { query: { projectId } }),
  addNode: (projectId, data) => http.post('/requirement-tree', data, { query: { projectId } }),
  renameNode: (projectId, id, name) => http.put('/requirement-tree/' + encodeURIComponent(id), { name }, { query: { projectId } }),
  removeNode: (projectId, id) => http.del('/requirement-tree/' + encodeURIComponent(id), { query: { projectId } }),
}

export function caseTreeApi(projectId) {
  const options = { query: { projectId } }
  return {
    list: () => http.get('/case-tree', options),
    add: data => http.post('/case-tree', data, options),
    rename: (id, name) => http.put('/case-tree/' + encodeURIComponent(id), { name }, options),
    remove: id => http.del('/case-tree/' + encodeURIComponent(id), options),
  }
}

/** AI 测试设计：服务端生成测试用例建议（流式），返回 {summary, cases}。 */
export function designCases(projectId, reqId, options, onEvent, signal) {
  return http.post('/requirement-design/' + encodeURIComponent(projectId) + '/' + encodeURIComponent(reqId),
    options, { query: { stream: true }, responseType: 'stream', allowJson: true, signal })
    .then(response => readStream(response, onEvent))
}

async function readStream(response, onEvent) {
  if (!response.ok || !response.data) throw new Error(response.message || '未建立设计连接，请检查后端服务')
  if (response.format === 'json') return response.data
  const reader = response.data.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop()
      for (const frame of frames) {
        if (!frame.startsWith('data:')) continue
        const event = JSON.parse(frame.slice(5))
        if (event.type === 'error') throw new Error(event.message)
        if (event.type === 'done') return event.data
        onEvent?.(event)
      }
      if (done) throw new Error('设计连接中断，请重试')
    }
  } finally {
    reader.releaseLock()
  }
}
