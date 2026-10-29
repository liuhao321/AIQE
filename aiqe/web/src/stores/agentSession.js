// stores/agentSession.js — 智能体会话（会话记录）的全局状态
//
// 一条「会话记录」= 一次对话的上下文说明：
//   关联的智能体 / 会话类型 / 工作空间目录 / 状态。
//
// 核心原则：**先定会话上下文（选不选智能体），再发起对话** ——
//   - 工作目录恒为**项目工作空间**（选了智能体也一样，智能体带的是能力不是目录）
//   - 选了智能体 → 对话全文**归档**到该智能体自己的目录（.aiqe/agents/agent_xxx）
//   - 没选 → 默认对话，不归档
//
// 会话记录由后端 `agent_sessions` 表管（见
// aiqe/backend/app/modules/agent_sessions/SPEC.md），
// 本 store 只负责「当前是哪条会话」+「历史列表」+「和对话状态对齐」。
import { defineStore } from 'pinia'
import { ref } from 'vue'

import { agentSessionApi } from '../api/agentSession.js'
import { useAuthStore } from './auth.js'
import { useChatStore } from './chat.js'
import { useCurrentProjectStore } from './currentProject.js'

/** 这个对话页的会话类型 */
export const CHAT_SESSION_TYPE = 'WEB界面分析'

/** 当前会话记录在 localStorage 里的 key 前缀（按用户存） */
const RECORD_KEY = 'aiqe:agent-session'

export const useAgentSessionStore = defineStore('agentSession', () => {
  const auth = useAuthStore()
  const chat = useChatStore()
  const projectStore = useCurrentProjectStore()

  const sessions = ref([])      // 历史会话列表
  const current = ref(null)     // 当前会话记录
  const loading = ref(false)    // 列表加载中
  const drawerOpen = ref(false) // 历史记录抽屉

  /** 当前用户维度的存储 key（换个账号登录不会串会话） */
  function recordKey() {
    const uid = auth.currentUser?.id || 'anon'
    return `${RECORD_KEY}:${uid}`
  }

  function readRecord() {
    try {
      const raw = localStorage.getItem(recordKey())
      return raw ? JSON.parse(raw) : null
    } catch {
      return null
    }
  }

  function saveRecord(record) {
    try {
      if (record) localStorage.setItem(recordKey(), JSON.stringify(record))
      else localStorage.removeItem(recordKey())
    } catch (e) { /* ignore */ }
  }

  /** 拉历史会话列表（当前项目下的） */
  async function loadSessions(projectId = projectStore.currentProjectId || '') {
    loading.value = true
    try {
      sessions.value = await agentSessionApi.list({ projectId })
    } catch (e) {
      sessions.value = []
    } finally {
      loading.value = false
    }
  }

  /** 新建会话记录，并把它设成当前会话
   *
   * `adopt = true` → 沿用当前的对话上下文（把已经在聊的一段对话登记成会话），
   * 用于「老会话没有记录」的情况，别把上下文弄丢。
   */
  async function createSession({
    agentId = '',
    sessionType = CHAT_SESSION_TYPE,
    title = '新会话',
    adopt = false,
  } = {}) {
    const projectId = projectStore.currentProjectId || ''
    if (!projectId) throw new Error('请先选择项目')
    const record = await agentSessionApi.create({
      projectId,
      agentId,
      sessionType,
      title,
      acpSessionId: adopt ? (chat.sessionId || '') : '',
    })
    current.value = record
    saveRecord(record)
    chat.bindSession(record)
    return record
  }

  /**
   * 发消息前确保有会话
   *
   * 当前会话的项目 / 智能体跟现在选的不一样 → 开一条新的；
   * 否则接着用当前这条。
   */
  async function ensureSession() {
    const projectId = projectStore.currentProjectId || ''
    if (!projectId) return null
    const agentId = chat.agentId || ''
    const cur = current.value
    if (
      cur &&
      cur.projectId === projectId &&
      (cur.agentId || '') === agentId &&
      cur.status === 'running'
    ) {
      chat.bindSession(cur)
      return cur
    }
    // 老会话（本地有对话上下文、但没有会话记录）→ 沿用它，别把上下文弄丢；
    // 其它情况（切了项目 / 切了智能体）→ 开一段全新的对话
    return createSession({ agentId, adopt: !cur && !!chat.sessionId })
  }

  /**
   * 切换智能体 → 换会话上下文
   *
   * 智能体决定了对话的**归档目录**（对话全文存到它自己的目录）和用哪些能力，
   * 所以换智能体 = 换一段对话：清空当前对话，下一次发消息时开新会话。
   */
  function selectAgent(agentId) {
    chat.setAgent(agentId)
    chat.clearConversation()
    current.value = null
    saveRecord(null)
  }

  /** 点「新会话」：立刻开一条新的会话记录 */
  async function newSession() {
    chat.clearConversation()
    current.value = null
    saveRecord(null)
    return createSession({ agentId: chat.agentId || '' })
  }

  /** 恢复历史会话：加载它的上下文（acpSessionId）与之前聊的消息 */
  async function restoreSession(record) {
    const detail = await agentSessionApi.find(record.id).catch(() => record)
    current.value = detail
    saveRecord(detail)
    chat.bindSession(detail)
    // 会话里的智能体被删了 → 退回默认对话（否则发消息会 404）
    if (detail.agentId && !chat.agents.some((a) => a.id === detail.agentId)) {
      chat.setAgent('')
    }
    const messages = await agentSessionApi.messages(detail.id).catch(() => [])
    chat.setMessages(messages)
    drawerOpen.value = false
    return detail
  }

  /** 停止 / 取消会话 */
  async function stopSession(id) {
    const updated = await agentSessionApi.stop(id)
    if (current.value?.id === id) {
      current.value = updated
      saveRecord(updated)
    }
    await loadSessions()
    return updated
  }

  /** 删除会话（连同它的对话内容） */
  async function deleteSession(id) {
    await agentSessionApi.remove(id)
    if (current.value?.id === id) {
      current.value = null
      saveRecord(null)
      chat.clearConversation()
    }
    await loadSessions()
  }

  /** 刷新页面后恢复当前会话（会话记录被删了 → 清掉，重新开始） */
  async function restore() {
    const saved = readRecord()
    if (!saved?.id) return null
    try {
      const detail = await agentSessionApi.find(saved.id)
      current.value = detail
      saveRecord(detail)
      chat.bindSession(detail)
      // 会话里的智能体被删了 → 退回默认对话（否则发消息会 404）
      if (detail.agentId && !chat.agents.some((a) => a.id === detail.agentId)) {
        chat.setAgent('')
      }
      // 本地没有对话内容（换过浏览器 / 清过缓存）→ 从后端拉
      if (!chat.messages.length) {
        const messages = await agentSessionApi.messages(detail.id).catch(() => [])
        if (messages.length) chat.setMessages(messages)
      }
      return detail
    } catch (e) {
      current.value = null
      saveRecord(null)
      return null
    }
  }

  return {
    sessions,
    current,
    loading,
    drawerOpen,
    loadSessions,
    createSession,
    ensureSession,
    selectAgent,
    newSession,
    restoreSession,
    stopSession,
    deleteSession,
    restore,
  }
})
