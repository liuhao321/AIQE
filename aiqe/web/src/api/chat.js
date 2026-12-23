// api/chat.js — AI 对话
//
// - send()   一次性问答，走统一封装 http.js
// - stream() SSE 流式问答。
//   EventSource 不能自定义请求头（带不了 Authorization），所以这里用
//   fetch + ReadableStream 自己解析 SSE 帧；token 仍从 http.js 取，保证
//   与其他接口的登录态处理一致。
import { http, getToken, setToken } from './http.js'
import { API_BASE, USER_KEY } from '../config.js'

/** 把 SSE 的一帧（不含结尾空行）解析成事件对象；不是 data: 帧则返回 null */
function parseFrame(frame) {
  const line = frame.split('\n').find((l) => l.startsWith('data:'))
  if (!line) return null
  try {
    return JSON.parse(line.slice(5).trim())
  } catch {
    return null
  }
}

export const chatApi = {
  /** 删除会话（清掉服务端存的上下文） */
  deleteSession: (sessionId) =>
    http.del(`/chat/sessions/${encodeURIComponent(sessionId)}`),

  /**
   * 流式问答：把 SSE 帧逐个回调出去
   *
   * @param {string} message           用户说的话
   * @param {object} opts
   * @param {string} opts.sessionId     会话 id（带上就能接上上一轮上下文）
   * @param {string} opts.projectId     绑定的项目 id（带上就能读写项目工作空间）
   * @param {string} opts.modelId       模型中心的模型配置 id（为空则后端用默认模型）
   * @param {string} opts.agentId       智能体 id（带上就按智能体的配置对话；为空则默认对话）
   * @param {string[]} opts.knowledgePaths 选中的知识库文件夹（相对「AI-知识库」根的路径）；
   *                                     带上后后端会把这些路径追加到用户消息里，
   *                                     让智能体自己去读那些文件
   * @param {object} handlers
   * @param {Function} handlers.onStart  收到 start 事件（带模型名 / 会话 id / 智能体名 /
   *                                     工作目录 workspace / 归档目录 record_dir）
   * @param {Function} handlers.onDelta  收到一段增量文本
   * @param {Function} handlers.onDone   流正常结束
   * @param {Function} handlers.onError  出错（网络错误 / 业务错误）
   * @param {AbortSignal} handlers.signal 外部中断
   */
  async stream(message, { sessionId = '', projectId = '', environmentKey = '', modelId = '', agentId = '', promptIds = [], knowledgePaths = [], onStart, onDelta, onTool, onModel, onDone, onError, signal } = {}) {
    let res
    try {
      res = await fetch(`${API_BASE}/chat/stream`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${getToken()}`,
        },
        body: JSON.stringify({
          message,
          session_id: sessionId,
          project_id: projectId,
          environment_key: environmentKey,
          model_id: modelId,
          agent_id: agentId,
          prompt_ids: promptIds,
          knowledge_paths: knowledgePaths,
        }),
        signal,
      })
    } catch (e) {
      if (e?.name !== 'AbortError') onError?.(e?.message || '网络错误，无法连接后端')
      return
    }

    // 鉴权 / 参数校验失败时，后端返回的是普通 JSON（不是 SSE）
    if (!res.ok) {
      let msg = `请求失败（HTTP ${res.status}）`
      try {
        const j = await res.json()
        if (j?.message) msg = j.message
      } catch {
        /* 非 JSON 响应，用默认文案 */
      }
      if (res.status === 401) handleUnauthorized()
      onError?.(msg)
      return
    }

    if (!res.body) {
      onError?.('当前浏览器不支持流式响应')
      return
    }

    const reader = res.body.getReader()
    const decoder = new TextDecoder('utf-8')
    let buffer = ''
    let finished = false
    try {
      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        // SSE 以空行分帧；最后一段可能不完整，留在 buffer 里等下一批
        const frames = buffer.split('\n\n')
        buffer = frames.pop() ?? ''
        for (const frame of frames) {
          const ev = parseFrame(frame)
          if (!ev) continue
          if (ev.type === 'start') onStart?.(ev)
          else if (ev.type === 'delta') onDelta?.(ev.content)
          // 工具执行进度：让前端能显示「AI 现在在跑哪个工具」
          else if (ev.type === 'tool') onTool?.(ev)
          else if (ev.type === 'model') onModel?.(ev)
          else if (ev.type === 'done') { finished = true; onDone?.() }
          else if (ev.type === 'error') { finished = true; onError?.(ev.message) }
        }
      }
    } catch (e) {
      if (e?.name !== 'AbortError') onError?.(e?.message || '流式连接中断')
    }
    // 流结束了但既没收到 done 也没收到 error —— 后端中途崩了
    // （例如接口 500）。必须报错，否则界面永远停在「思考中」。
    if (!finished) {
      onError?.('对话异常中断（后端出错，请查看后端日志）')
    }
  },
}

/** 登录态失效：与 http.js 的处理保持一致 */
function handleUnauthorized() {
  setToken(null)
  localStorage.removeItem(USER_KEY)
  window.dispatchEvent(new CustomEvent('auth:expired'))
  if (!location.hash.includes('/login')) location.hash = '#/login'
}
