// stores/chat.js — AI 对话的全局状态
//
// 四块状态：
//   1) 对话内容：messages / sessionId / sending / modelName
//   2) 右侧面板：panelOpen（默认展开，可折叠；选择记到 localStorage）
//   3) 会话持久化：sessionId + messages 存 localStorage，刷新页面能接上上下文
//   4) 模型选择：models（模型中心的可用模型）/ modelId（当前选中的模型配置 id）
//
// 后端按 session_id 存 AgentScope 的 AgentState，所以只要带上同一个
// session_id，模型就能接上上一轮的内容（真正的多轮）。
import { defineStore } from 'pinia'
import { ref } from 'vue'

import { chatApi } from '../api/chat.js'
import { modelApi } from '../api/model.js'
import { useAuthStore } from './auth.js'
import { useCurrentProjectStore } from './currentProject.js'

const PANEL_KEY = 'aiqe:chat-panel-open'
const MODEL_KEY = 'aiqe:chat-model-id'
const HISTORY_PREFIX = 'aiqe:chat-history:'

// 上游模型不逐字返回时，用这个速度做「逐字显示」的效果（字符/秒）
const REVEAL_SPEED = 45
const REVEAL_TICK = 16

export const useChatStore = defineStore('chat', () => {
  const auth = useAuthStore()
  const projectStore = useCurrentProjectStore()

  const messages = ref([])
  const sessionId = ref('')
  const sending = ref(false)
  const modelName = ref('')
  const panelOpen = ref(readPanelOpen())

  // ---- 模型选择 ----
  const models = ref([])          // 模型中心的可用模型（带 providerLabel）
  const modelId = ref(readModelId())   // 当前选中的模型配置 id
  const loadingModels = ref(false)

  let seq = 0
  let revealTimer = null
  let lastTick = 0
  let controller = null
  let modelsPromise = null
  let modelsLoaded = false

  /** 当前用户维度的历史存储 key（换个账号登录不会串会话） */
  function historyKey() {
    const uid = auth.currentUser?.id || 'anon'
    return `${HISTORY_PREFIX}${uid}`
  }

  function readPanelOpen() {
    try {
      const raw = localStorage.getItem(PANEL_KEY)
      return raw === null ? true : raw === '1'
    } catch {
      return true
    }
  }

  function togglePanel() {
    panelOpen.value = !panelOpen.value
    try {
      localStorage.setItem(PANEL_KEY, panelOpen.value ? '1' : '0')
    } catch (e) { /* ignore */ }
  }

  /* ---------------- 模型选择 ---------------- */

  function readModelId() {
    try {
      return localStorage.getItem(MODEL_KEY) || ''
    } catch {
      return ''
    }
  }

  function saveModelId(id) {
    try {
      if (id) localStorage.setItem(MODEL_KEY, id)
      else localStorage.removeItem(MODEL_KEY)
    } catch (e) { /* ignore */ }
  }

  /**
   * 拉取模型中心的可用模型，并决定默认选中谁
   *
   * 优先级：上次选的（还在） → 「设为默认」的那条 → 第一条
   * 都没有 → 留空（后端会回退到 backend/.env 的模型配置）
   */
  async function loadModels(force = false) {
    if (modelsLoaded && !force) return models.value
    if (modelsPromise) return modelsPromise   // 已有请求在飞，等它就行

    loadingModels.value = true
    modelsPromise = (async () => {
      try {
        const [list, providers] = await Promise.all([
          modelApi.list(),
          modelApi.providers(),
        ])
        const labels = {}
        for (const p of providers) labels[p.value] = p.label
        models.value = (list || []).map((m) => ({
          ...m,
          providerLabel: labels[m.provider] || m.provider,
        }))

        const saved = readModelId()
        let next = ''
        if (saved && models.value.some((m) => m.id === saved)) {
          next = saved
        } else {
          const def = models.value.find((m) => m.isDefault)
          next = def ? def.id : (models.value[0]?.id || '')
        }
        modelId.value = next
        saveModelId(next)
        modelsLoaded = true
        return models.value
      } catch (e) {
        models.value = []
        return []
      } finally {
        loadingModels.value = false
        modelsPromise = null
      }
    })()

    return modelsPromise
  }

  /** 切换模型（记到 localStorage，下次打开还在） */
  function setModel(id) {
    modelId.value = id || ''
    saveModelId(modelId.value)
  }

  /** 当前选中的模型对象 */
  function currentModel() {
    return models.value.find((m) => m.id === modelId.value) || null
  }

  /** 把当前会话写回 localStorage（刷新后能接上） */
  function persist() {
    try {
      localStorage.setItem(
        historyKey(),
        JSON.stringify({ sessionId: sessionId.value, messages: messages.value }),
      )
    } catch (e) { /* ignore */ }
  }

  /** 恢复上次会话 */
  function restore() {
    try {
      const raw = localStorage.getItem(historyKey())
      if (!raw) return
      const data = JSON.parse(raw)
      if (Array.isArray(data?.messages)) {
        messages.value = data.messages
        seq = messages.value.length
      }
      if (data?.sessionId) sessionId.value = data.sessionId
    } catch (e) { /* ignore */ }
  }

  function nowText() {
    const d = new Date()
    const p = (n) => String(n).padStart(2, '0')
    return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
  }

  /* ---------------- 逐字显示 ---------------- */

  function ensureReveal() {
    if (revealTimer) return
    lastTick = performance.now()
    revealTimer = setInterval(() => {
      const now = performance.now()
      const dt = now - lastTick
      lastTick = now
      let animating = false
      for (const m of messages.value) {
        if (m.revealed < m.content.length) {
          m.revealed = Math.min(m.content.length, m.revealed + (dt / 1000) * REVEAL_SPEED)
          m.shown = Math.floor(m.revealed)
          animating = true
        }
      }
      if (!animating) stopReveal()
    }, REVEAL_TICK)
  }

  function stopReveal() {
    if (revealTimer) {
      clearInterval(revealTimer)
      revealTimer = null
    }
  }

  /* ---------------- 发送 ---------------- */

  async function send(text) {
    const content = String(text || '').trim()
    if (!content || sending.value) return

    sending.value = true
    controller = new AbortController()

    messages.value.push({
      id: ++seq,
      role: 'user',
      content,
      shown: content.length,
      revealed: content.length,
      time: nowText(),
    })
    const replyIdx = messages.value.push({
      id: ++seq,
      role: 'agent',
      content: '',
      shown: 0,
      revealed: 0,
      time: nowText(),
      streaming: true,
    }) - 1

    await chatApi.stream(content, {
      sessionId: sessionId.value,
      projectId: projectStore.currentProjectId || '',
      modelId: modelId.value || '',
      signal: controller.signal,
      onStart: (ev) => {
        modelName.value = ev?.model || ''
        // 后端新建了会话 → 记下来，下一轮就能接上
        if (ev?.session_id && ev.session_id !== sessionId.value) {
          sessionId.value = ev.session_id
        }
      },
      onDelta: (chunk) => {
        messages.value[replyIdx].content += chunk
        ensureReveal()
      },
      onDone: () => {
        messages.value[replyIdx].streaming = false
      },
      onError: (msg) => {
        const m = messages.value[replyIdx]
        m.streaming = false
        if (!m.content) m.content = `⚠️ ${msg}`
      },
    })

    messages.value[replyIdx].streaming = false
    sending.value = false
    controller = null
    persist()
  }

  function stop() {
    controller?.abort()
  }

  /** 新建会话：清空界面 + 丢掉服务端那份上下文 */
  async function newSession() {
    const old = sessionId.value
    stopReveal()
    messages.value = []
    sessionId.value = ''
    modelName.value = ''
    seq = 0
    persist()
    if (old) {
      try {
        await chatApi.deleteSession(old)
      } catch (e) { /* 删不掉也不影响新会话 */ }
    }
  }

  function dispose() {
    stopReveal()
    controller?.abort()
  }

  return {
    messages,
    sessionId,
    sending,
    modelName,
    panelOpen,
    models,
    modelId,
    loadingModels,
    togglePanel,
    restore,
    persist,
    send,
    stop,
    newSession,
    dispose,
    loadModels,
    setModel,
    currentModel,
  }
})
