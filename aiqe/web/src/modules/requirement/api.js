import { http } from '../../api/http'

async function readReview(response, onEvent) {
  if (!response.ok || !response.data) throw new Error(response.message || '未建立评审连接，请检查后端服务版本')
  if (response.format === 'json' && response.data?.id) return response.data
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
        if (event.type === 'done' && event.data?.id) return event.data
        onEvent(event)
      }
      if (done) throw new Error('评审连接中断，请刷新确认保存状态后重试')
    }
  } catch (e) {
    if (e instanceof TypeError || e instanceof SyntaxError) throw new Error('评审数据传输异常，请刷新确认保存状态后重试')
    throw e
  } finally {
    reader.releaseLock()
  }
}

export function reviews(pid) {
  const base = '/requirement-reviews/' + encodeURIComponent(pid)
  async function unwrap(promise) {
    const r = await promise
    if (!r.ok) throw new Error(r.message || '请求失败，请重试')
    return r.data
  }
  return {
    import: data => unwrap(http.post(base + '/import', data)),
    async run(id, options, onEvent, signal) {
      const response = await http.post(base + '/' + encodeURIComponent(id) + '/review', options, {
        query: { stream: true }, responseType: 'stream', allowJson: true, signal,
      })
      return readReview(response, onEvent)
    },
    blob: id => unwrap(http.get(base + (id ? '/files/' + id : '/template'), { responseType: 'blob' })),
  }
}
export function download(blob, name) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
