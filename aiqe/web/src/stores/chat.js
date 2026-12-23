// stores/chat.js — AI 对话的全局状态
//
// 六块状态：
//   1) 对话内容：messages / sessionId / sending / modelName
//   2) 右侧面板：panelOpen（默认收起，可折叠；选择记到 localStorage）
//   3) 会话持久化：sessionId + messages 存 localStorage，刷新页面能接上上下文
//   4) 模型选择：models（模型中心的可用模型）/ modelId（当前选中的模型配置 id）
//   5) 智能体选择：agents（当前项目下的智能体）/ agentId（当前选中的智能体 id）
//   6) 路径：workspace（工作目录 = 项目工作空间）/ recordDir（对话归档目录）
//   7) 知识库选择：knowledgePaths（选中的知识库文件夹，按项目分别记）
//
// 「会话记录」（智能体 / 会话类型 / 工作空间目录 / 状态）由 `stores/agentSession.js`
// 管理，本 store 只负责把 `sessionId`（= 会话记录的 acpSessionId）与对话内容对上。
//
// 后端按 session_id 存 AgentScope 的 AgentState，所以只要带上同一个
// session_id，模型就能接上上一轮的内容（真正的多轮）。
import { defineStore } from 'pinia'
import { computed, ref, watch, onScopeDispose } from 'vue'

import { agentApi } from '../api/agent.js'
import { chatApi } from '../api/chat.js'
import { modelApi } from '../api/model.js'
import { useAuthStore } from './auth.js'
import { useCurrentProjectStore } from './currentProject.js'

const PANEL_KEY = 'aiqe:chat-panel-open'
const MODEL_KEY = 'aiqe:chat-model-id'
const AGENT_KEY = 'aiqe:chat-agent-id'
const KB_PATHS_PREFIX = 'aiqe:chat-kb-paths:'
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
  // 窄屏对话浮在业务页上方，单独开合，不改变桌面端的停靠偏好。
  const overlay = window.matchMedia('(max-width: 1080px)')
  const panelOpen = ref(!overlay.matches && readPanelOpen())
  function onLayoutChange() {
    panelOpen.value = !overlay.matches && readPanelOpen()
  }
  overlay.addEventListener('change', onLayoutChange)
  onScopeDispose(() => overlay.removeEventListener('change', onLayoutChange))

  // ---- 路径（后端回报的，权威）----
  const workspace = ref('')   // 当前工作目录（文件工具的根目录）= 项目工作空间
  const recordDir = ref('')   // 对话归档目录（选了智能体才有）

  // ---- 模型选择 ----
  const models = ref([])          // 模型中心的可用模型（带 providerLabel）
  const modelId = ref(readModelId())   // 当前选中的模型配置 id
  const loadingModels = ref(false)

  // ---- 智能体选择 ----
  const agents = ref([])              // 当前项目下的智能体
  const agentId = ref('')             // 当前选中的智能体 id（'' = 默认对话）
  const loadingAgents = ref(false)

  // ---- 知识库选择 ----
  // 选中的知识库文件夹（相对「AI-知识库」根的路径；'' = 整个知识库）
  const knowledgePaths = ref([])

  // ---- 任务提示词 ----
  // 本轮要启用的提示词 id（提示词中心）；会作为系统提示词注入
  const promptIds = ref([])

  let seq = 0
  let revealTimer = null
  let lastTick = 0
  let controller = null
  let modelsPromise = null
  let modelsLoaded = false
  let agentsLoaded = false
  let agentsProjectId = ''

  // 会话按账号和项目隔离。草稿仅在当前页面内保留，不写入本地存储。
  const scope = computed(() => {
    const uid = auth.currentUser?.id
    const pid = projectStore.currentProject?.id
    return uid != null && pid ? `${uid}:${pid}` : ''
  })
  const drafts = ref(new Map())
  const draft = computed({
    get: () => drafts.value.get(scope.value) || '',
    set: text => text ? drafts.value.set(scope.value, text) : drafts.value.delete(scope.value),
  })
  const focusRequest = ref(0)
  const injectedPrompts = ref([])
  function startDesign() {
    if (!panelOpen.value) togglePanel()
    if (!draft.value && !sending.value) {
      draft.value = '请根据以下需求梳理正常、异常和边界测试点，再生成包含前置条件、步骤、预期结果和优先级的测试用例。信息不足时先向我确认。\n需求：'
    }
    focusRequest.value++
  }
  function historyKey() {
    return HISTORY_PREFIX + scope.value
  }

  watch(scope, () => {
    if (!auth.currentUser) drafts.value.clear()
    clearConversation(false)
    agentId.value = ''
    agents.value = []
    agentsLoaded = false
    injectedPrompts.value = []
    promptIds.value = []
    loadKnowledgePaths(projectStore.currentProject?.id || '')
  }, { flush: 'sync' })

  function readPanelOpen() {
    try {
      const raw = localStorage.getItem(PANEL_KEY)
      return raw === '1'
    } catch {
      return false
    }
  }

  function togglePanel() {
    panelOpen.value = !panelOpen.value
    if (overlay.matches) return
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

  /* ---------------- 智能体选择 ---------------- */

  /**
   * 选中的智能体按**项目**分别记
   * （智能体本身是按项目隔离的，切项目不该把上一个项目的选择冲掉）
   */
  function agentKey(projectId) {
    return projectId ? `${AGENT_KEY}:${projectId}` : ''
  }

  function readAgentId(projectId) {
    const key = agentKey(projectId)
    if (!key) return ''
    try {
      return localStorage.getItem(key) || ''
    } catch {
      return ''
    }
  }

  function saveAgentId(projectId, id) {
    const key = agentKey(projectId)
    if (!key) return
    try {
      if (id) localStorage.setItem(key, id)
      else localStorage.removeItem(key)
    } catch (e) { /* ignore */ }
  }

  /**
   * 拉取当前项目下的智能体（智能体中心），并决定默认选中谁
   *
   * 上次在这个项目下选的那个还在 → 继续选它；不在了（被删了）→ 回到「默认对话」。
   */
  async function loadAgents(force = false) {
    const projectId = projectStore.currentProjectId || ''
    if (!projectId) {
      agents.value = []
      agentId.value = ''
      agentsLoaded = false
      agentsProjectId = ''
      return []
    }
    if (agentsLoaded && !force && agentsProjectId === projectId) return agents.value

    const key = scope.value
    loadingAgents.value = true
    try {
      const list = await agentApi.list(projectId)
      if (key !== scope.value) return []
      agents.value = Array.isArray(list) ? list : []

      const saved = readAgentId(projectId)
      agentId.value = agents.value.some((a) => a.id === saved) ? saved : ''
      saveAgentId(projectId, agentId.value)

      agentsLoaded = true
      agentsProjectId = projectId
      return agents.value
    } catch (e) {
      if (key !== scope.value) return []
      // 拉取失败（后端没起 / 网络问题）→ 先别动记忆的选择，等下次成功再说
      agents.value = []
      agentId.value = ''
      return []
    } finally {
      loadingAgents.value = false
    }
  }

  /** 切换智能体（记到 localStorage，下次打开还在） */
  function setAgent(id) {
    const projectId = projectStore.currentProjectId || ''
    agentId.value = id || ''
    saveAgentId(projectId, agentId.value)
  }

  /** 当前选中的智能体对象 */
  function currentAgent() {
    return agents.value.find((a) => a.id === agentId.value) || null
  }

  /* ---------------- 知识库选择 ---------------- */

  /**
   * 选中的知识库文件夹**按项目分别记**
   *
   * 知识库是项目级的（A 项目里的文件夹路径在 B 项目里不存在），
   * 所以切项目时不能把上一个项目的选择带过去。
   */
  function kbKey(projectId) {
    return projectId ? `${KB_PATHS_PREFIX}${projectId}` : ''
  }

  /** 读回某个项目记住的知识库选择 */
  function loadKnowledgePaths(projectId = projectStore.currentProjectId || '') {
    const key = kbKey(projectId)
    if (!key) {
      knowledgePaths.value = []
      return []
    }
    try {
      const raw = localStorage.getItem(key)
      const list = raw ? JSON.parse(raw) : []
      knowledgePaths.value = Array.isArray(list) ? list : []
    } catch {
      knowledgePaths.value = []
    }
    return knowledgePaths.value
  }

  /** 设置本轮启用的任务提示词 */
  function setPromptIds(ids) {
    promptIds.value = Array.isArray(ids) ? ids.filter(Boolean) : []
    return promptIds.value
  }

  /** 设置当前项目的知识库选择（并记住） */
  function setKnowledgePaths(paths) {
    const list = Array.isArray(paths) ? paths.filter(p => typeof p === 'string') : []
    knowledgePaths.value = list
    const key = kbKey(projectStore.currentProjectId || '')
    if (!key) return
    try {
      if (list.length) localStorage.setItem(key, JSON.stringify(list))
      else localStorage.removeItem(key)
    } catch (e) { /* ignore */ }
  }

  /** 把当前会话写回 localStorage（刷新后能接上） */
  function persist() {
    if (!scope.value) return
    try {
      localStorage.setItem(
        historyKey(),
        JSON.stringify({ sessionId: sessionId.value, messages: messages.value }),
      )
    } catch (e) { /* ignore */ }
  }

  /** 恢复上次会话 */
  function restore(legacySessionId) {
    try {
      let raw = localStorage.getItem(historyKey())
      if (!raw && legacySessionId) {
        const legacy = localStorage.getItem(HISTORY_PREFIX + auth.currentUser.id)
        if (JSON.parse(legacy)?.sessionId === legacySessionId) raw = legacy
      }
      if (!raw) return
      const data = JSON.parse(raw)
      if (Array.isArray(data?.messages)) {
        messages.value = data.messages
        for (const m of messages.value) {
          m.shown = m.revealed = m.content.length
          finishMessage(m)
        }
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
    const stream = new AbortController()
    controller = stream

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
      // 工具执行轨迹（后端 tool 事件）—— 长任务期间让用户看得见在干什么
      tools: [],
      thinking: false,
    }) - 1

    // 出错时把错误文案带回去（'' = 没出错）
    // 由调用方决定怎么提示 —— store 不碰 UI（约定见本文件头）
    let error = ''

    await chatApi.stream(content, {
      sessionId: sessionId.value,
      projectId: projectStore.currentProjectId || '',
      environmentKey: projectStore.environment,
      modelId: modelId.value || '',
      agentId: agentId.value || '',
      promptIds: promptIds.value,
      knowledgePaths: knowledgePaths.value,
      signal: controller.signal,
      onStart: (ev) => {
        if (controller !== stream) return
        modelName.value = ev?.model || ''
        messages.value[replyIdx].skills = Array.isArray(ev?.skills) ? ev.skills : []
        messages.value[replyIdx].resources = ev?.resources || []
        // 工作目录 / 归档目录（后端算好的绝对路径，权威）
        workspace.value = ev?.workspace || ''
        recordDir.value = ev?.record_dir || ''
        // 后端新建了会话 → 记下来，下一轮就能接上
        if (ev?.session_id && ev.session_id !== sessionId.value) {
          sessionId.value = ev.session_id
        }
      },
      onDelta: (chunk) => {
        if (controller !== stream) return
        messages.value[replyIdx].content += chunk
        ensureReveal()
      },
      onModel: (ev) => {
        if (controller !== stream) return
        // 模型思考阶段：工具跑完、等下一段文字时，界面不会"死"
        messages.value[replyIdx].thinking = ev?.phase === 'start'
      },
      onTool: (ev) => {
        if (controller !== stream) return
        const m = messages.value[replyIdx]
        if (!m.tools) m.tools = []
        const list = m.tools
        const id = ev?.id || ev?.name || String(list.length)
        const idx = list.findIndex((t) => t.id === id)
        // 后端 state 取值：success / error / denied / interrupted
        // 只有 success 算成功，其余都算失败（别把「被拒绝」显示成完成）
        const raw = String(ev?.state || '').toLowerCase()
        const state = ev?.phase === 'end'
          ? (raw === 'success' ? 'success' : 'error')
          : 'running'
        if (idx >= 0) {
          list[idx].state = state
          if (ev?.name) list[idx].name = ev.name
        } else {
          list.push({ id, name: ev?.name || '工具', state })
        }
        if (state === 'success' && ev?.destination) {
          list[idx >= 0 ? idx : list.length - 1].destination = ev.destination
        }
      },
      onDone: () => {
        if (controller !== stream) return
        messages.value[replyIdx].streaming = false
      },
      onError: (msg) => {
        if (controller !== stream) return
        error = msg || '未知错误'
        const m = messages.value[replyIdx]
        m.streaming = false
        if (!m.content) {
          m.content = `⚠️ ${msg}`
          // 错误要**立刻**整段显示出来。
          // 逐字动画只由 delta 启动（onDelta → ensureReveal），
          // 一次 delta 都没有时动画根本没跑，shown 停在 0 → 气泡是空的，
          // 用户只看到一条空消息 + 一个闪烁的光标。
          m.shown = m.content.length
          m.revealed = m.content.length
        }
      },
    })

    if (controller !== stream) return
    finishMessage(messages.value[replyIdx])
    sending.value = false
    controller = null
    persist()
    return error
  }

  function finishMessage(message) {
    message.streaming = false
    message.thinking = false
    for (const tool of message.tools || []) {
      if (tool.state === 'running') tool.state = 'unknown'
    }
  }

  function stop() {
    controller?.abort()
  }

  /** 新建会话：清空界面 + 丢掉当前会话的上下文
   *
   * 注意：**不删服务端那份对话状态** —— 历史会话要能从「历史记录」里点回来继续聊。
   * 会话记录本身（智能体 / 类型 / 工作空间）由 `stores/agentSession.js` 负责。
   */
  function clearConversation(save = true) {
    dispose()
    controller = null
    sending.value = false
    messages.value = []
    sessionId.value = ''
    modelName.value = ''
    workspace.value = ''
    recordDir.value = ''
    seq = 0
    if (save) persist()
  }

  /** 绑定一个会话记录（恢复历史会话 / 新建会话后用）
   *
   * 记录里的 `acpSessionId` 就是对话上下文用的 session_id；
   * 记录里的 `agentId` 就是这个会话绑定的智能体。
   */
  function bindSession(record) {
    sessionId.value = record?.acpSessionId || ''
    if (record && record.agentId !== undefined) {
      agentId.value = record.agentId || ''
    }
  }

  /** 用后端返回的消息列表覆盖当前对话（恢复历史会话用） */
  function setMessages(list) {
    const rows = Array.isArray(list) ? list : []
    messages.value = rows.map((m) => {
      const content = m.content || ''
      return {
        id: ++seq,
        role: m.role === 'user' ? 'user' : 'agent',
        content,
        shown: content.length,
        revealed: content.length,
        time: '',
      }
    })
    persist()
  }

  function dispose() {
    stopReveal()
    controller?.abort()
  }

  return {
    scope, draft, startDesign, focusRequest, injectedPrompts,
    messages,
    sessionId,
    sending,
    modelName,
    panelOpen,
    workspace,
    recordDir,
    models,
    modelId,
    loadingModels,
    agents,
    agentId,
    loadingAgents,
    knowledgePaths,
    promptIds,
    setPromptIds,
    togglePanel,
    restore,
    persist,
    send,
    stop,
    clearConversation,
    bindSession,
    setMessages,
    dispose,
    loadModels,
    setModel,
    currentModel,
    loadAgents,
    setAgent,
    currentAgent,
    loadKnowledgePaths,
    setKnowledgePaths,
  }
})
