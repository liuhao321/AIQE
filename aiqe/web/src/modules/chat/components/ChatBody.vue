<!--
  components/ChatBody.vue — 对话主体（右侧面板 / 整页两种形态共用）

  状态全部来自 stores/chat.js，所以面板和整页看到的是同一段对话。
-->
<template>
  <div class="chat-body-root" :class="{ 'in-panel': showCollapse }">
    <!-- ==================== 顶部 ==================== -->
    <header class="chat-header">
      <div class="chat-header-left">
        <el-icon class="chat-header-icon"><ChatDotRound /></el-icon>
        <h1>AI 对话</h1>
        <el-tag v-if="chat.modelName" size="small" effect="plain" type="info">
          {{ chat.modelName }}
        </el-tag>
      </div>
      <div class="chat-header-right">
        <el-tooltip content="历史会话" placement="bottom">
          <el-button size="small" plain :icon="Clock" :disabled="sessionStore.restoring || preparing" @click="onOpenHistory" />
        </el-tooltip>
        <el-tooltip content="新会话（清空上下文）" placement="bottom">
          <el-button
            size="small"
            plain
            :icon="Delete"
            :disabled="chat.sending || preparing || sessionStore.restoring || (!chat.messages.length && !sessionStore.current)"
            @click="onNewSession"
          >
            新会话
          </el-button>
        </el-tooltip>
        <el-tooltip v-if="showCollapse" content="收起面板" placement="bottom">
          <div class="chat-header-icon-btn" @click="chat.togglePanel()">
            <el-icon><DArrowRight /></el-icon>
          </div>
        </el-tooltip>
      </div>
    </header>

    <!-- 智能体选择 + 摘要（对话页顶部）：先定会话上下文，再发起对话 -->
    <div class="chat-agent-bar">
      <AgentPicker />
      <!-- 工作目录 / 对话归档目录：默认折叠，点击展开（路径太长，常驻显示太占地方） -->
      <div class="chat-path-info">
        <button class="path-toggle" type="button" @click="pathExpanded = !pathExpanded">
          <el-icon><FolderOpened /></el-icon>
          <span>路径信息</span>
          <el-icon class="toggle-arrow" :class="{ open: pathExpanded }"><ArrowDown /></el-icon>
        </button>
        <template v-if="pathExpanded">
          <div class="path-line" :title="workDir">
            工作目录：{{ workDir || '未绑定项目工作空间' }}
          </div>
          <div v-if="recordDir" class="path-line" :title="recordDir">
            对话归档：{{ recordDir }}
          </div>
        </template>
      </div>
    </div>

    <!-- ==================== 中间：消息列表 ==================== -->
    <div class="chat-body" ref="listRef">
      <div v-if="!chat.messages.length" class="chat-empty">
        <strong>{{ workspaceName || '尚未选择项目' }}</strong>
        <template v-if="workspaceName">
          <p class="chat-empty-tip">选择一项任务，补充信息后发送</p>
          <button v-for="item in starters" :key="item.title" class="starter" type="button"
            @click="insertStarter(item.text)">
            <el-icon><component :is="item.icon" /></el-icon>{{ item.title }}
          </button>
          <p class="chat-empty-tip">输入 / 可选择项目技能</p>
        </template>
        <el-button v-else @click="router.push('/project-center')">打开项目列表</el-button>
      </div>

      <div
        v-for="m in chat.messages"
        :key="m.id"
        class="msg-row"
        :class="m.role === 'user' ? 'msg-row-user' : 'msg-row-agent'"
      >
        <div class="msg-avatar">
          <el-icon v-if="m.role === 'agent'"><Cpu /></el-icon>
          <el-icon v-else><User /></el-icon>
        </div>

        <div class="msg-main">
          <!-- 工具执行轨迹：AI 现在在跑什么（长任务期间不再像卡死） -->
          <div v-if="m.role === 'agent' && (m.resources?.length || m.skills?.length || m.tools?.length || m.thinking)" class="tool-trail">
            <div v-if="m.resources?.length" class="tool-row">{{m.resources.join('　')}}</div>
            <div v-if="m.skills?.length" class="tool-row">已加载 Skill · {{ m.skills.join('、') }}</div>
            <div
              v-for="t in m.tools"
              :key="t.id"
              class="tool-row"
              :class="'tool-' + t.state"
            >
              <el-icon class="tool-icon">
                <Loading v-if="t.state === 'running'" class="is-loading" />
                <WarningFilled v-else-if="t.state !== 'success'" />
                <Check v-else />
              </el-icon>
              <span class="tool-name">{{ toolLabel(t.name) }}</span>
              <span class="tool-state">{{ toolStateText(t.state) }}</span>
              <el-button v-if="t.state==='success' && t.destination" link type="primary" size="small"
                @click="openResult(t.destination)">查看</el-button>
            </div>
            <div v-if="m.thinking && m.streaming" class="tool-row tool-thinking">
              <span class="tool-state">思考中…</span>
            </div>
          </div>
          <div class="msg-bubble" :class="m.role === 'user' ? 'bubble-user' : 'bubble-agent'">
            <!-- 用户消息：纯文本，保留换行 -->
            <div v-if="m.role === 'user'" class="msg-text">{{ m.content }}</div>

            <!-- Agent 消息 -->
            <template v-else>
              <!-- 思考中：还没收到第一个字 -->
              <div v-if="!m.content && m.streaming" class="thinking">
                <span class="thinking-dot"></span>
                <span class="thinking-dot"></span>
                <span class="thinking-dot"></span>
                <span class="thinking-label">思考中…</span>
              </div>
              <!-- 逐字显示中：先按纯文本渲染，避免半截 Markdown 抖动 -->
              <div v-else-if="m.shown < m.content.length" class="msg-text">
                {{ m.content.slice(0, m.shown) }}<span class="typing-caret"></span>
              </div>
              <!-- 完成：Markdown（换行 / 列表 / 代码块） -->
              <MarkdownBlock v-else :content="m.content" />
            </template>
          </div>
          <el-button v-if="m.role === 'agent' && !m.streaming && proposal(m.content)" type="primary" plain size="small"
            :loading="savingDrafts" @click="submitProposal(m.content)">送至用例管理评审</el-button>
          <div class="msg-meta">
            {{ m.role === 'user' ? '我' : 'AI 助手' }}<template v-if="m.time"> · {{ m.time }}</template>
          </div>
        </div>
      </div>
    </div>

    <!-- ==================== 底部：输入 ==================== -->
    <footer class="chat-input-bar">
      <!-- 能力 / 采集任务：折叠成一行小胶囊，点开是浮层，不占聊天区 -->
      <div class="chat-input-meta">
        <AgentCapabilityChips />
        <CollectTaskPanel :key="chat.scope" />
      </div>

      <div class="chat-input-wrap">
        <!-- /技能命令：输入 / 弹出技能选择面板，选中后以 /技能名 发送 -->
        <div v-if="slashVisible" class="slash-popover">
          <div class="slash-title">加载技能 · ↑↓ 选择 · Enter 确认</div>
          <template v-if="filteredSkills.length">
            <div
              v-for="(s, i) in filteredSkills"
              :key="s.name"
              class="slash-item"
              :class="{ active: i === slashIndex }"
              @mouseenter="slashIndex = i"
              @mousedown.prevent="pickSkill(s)"
            >
              <span class="slash-name">/{{ s.name }}</span>
              <span class="slash-desc">{{ s.description || '暂无说明' }}</span>
            </div>
          </template>
          <div v-else class="slash-empty">{{ slashEmptyText }}</div>
        </div>

        <el-input
          ref="inputRef"
          v-model="input"
          type="textarea"
          :rows="rows"
          resize="none"
          :disabled="chat.sending"
          placeholder='输入你的问题… 输入 "/" 可加载技能'
          @keydown="onKeydown"
        />
      </div>

      <!-- 本轮启用的任务提示词（会作为系统提示词注入） -->
      <div v-if="injectedPrompts.length" class="prompt-chips">
        <span v-for="p in injectedPrompts" :key="p.id" class="prompt-chip">
          {{ p.name }}
          <button type="button" class="prompt-chip-close" title="移除" @click="removePrompt(p.id)">×</button>
        </span>
        <span class="prompt-chip-tip">已作为系统提示词注入本轮对话</span>
      </div>

      <div class="chat-input-actions">
        <!-- 技能快捷选择：挑一个技能插成 /技能名，录制的驱动入口就靠它 -->
        <SkillPicker
          v-model="input"
          :disabled="chat.sending"
          @open="slashDismissed = true"
          @picked="focusInput"
        />

        <!-- 知识库选择：勾选项目知识库里的文件夹，发消息时告诉智能体去读那些文件 -->
        <KnowledgePicker />

        <!-- 任务提示词：选中后作为**系统提示词**注入本轮对话（与 Skill 协同） -->
        <PromptQuickPicker
          v-model="input"
          mode="select"
          label="任务提示词"
          :disabled="chat.sending"
          @open="slashDismissed = true"
          @select="addPrompt"
        />

        <!-- 提示词快捷选择：从「提示词中心」挑一条插进输入框 -->
        <PromptQuickPicker
          v-model="input"
          :disabled="chat.sending"
          @open="slashDismissed = true"
          @picked="focusInput"
        />

        <!-- 模型选择：用「模型中心」里配置的模型（智能体自己绑了模型时以智能体为准） -->
        <el-tooltip
          content="该智能体已绑定模型，以绑定的为准"
          :disabled="!agentLocksModel"
          placement="top"
        >
          <el-select
            v-model="chat.modelId"
            class="model-select"
            size="small"
            :loading="chat.loadingModels"
            :disabled="chat.sending || !chat.models.length || agentLocksModel"
            :placeholder="chat.models.length ? '选择模型' : '模型中心未配置'"
            @change="chat.setModel"
          >
            <el-option v-for="m in chat.models" :key="m.id" :label="m.name" :value="m.id">
              <span class="opt-name">{{ m.name }}</span>
              <span class="opt-extra">{{ m.modelCode }} · {{ m.providerLabel }}</span>
              <el-tag v-if="m.isDefault" size="small" type="warning" effect="plain">默认</el-tag>
            </el-option>
          </el-select>
        </el-tooltip>

        <span class="chat-status">
          <template v-if="chat.sending">思考中…</template>
          <template v-else>Enter 发送 · Shift+Enter 换行</template>
        </span>

        <div class="chat-buttons">
          <el-button v-if="chat.sending" plain type="danger" @click="chat.stop()">停止</el-button>
          <el-button
            v-else
            type="primary"
            :icon="Promotion"
            :disabled="!input.trim() || preparing || sessionStore.restoring || !chat.scope"
            @click="onSend"
          >
            发送
          </el-button>
        </div>
      </div>
    </footer>

    <!-- 历史会话：列出所有会话，点一条可以恢复 -->
    <SessionHistoryDrawer v-model:visible="historyVisible" />
  </div>
</template>

<script setup>
import { ref, computed, watch, nextTick, onMounted, toRef } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRouter } from 'vue-router'
import { ArrowDown, ChatDotRound, Check, Clock, Cpu, DArrowRight, Delete, FolderOpened, Loading, Promotion, User, WarningFilled } from '@element-plus/icons-vue'

import { useAgentSessionStore } from '../../../stores/agentSession.js'
import { useChatStore } from '../../../stores/chat.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { skillApi } from '../../../api/skill.js'
import AgentCapabilityChips from '../../agent-session/components/AgentCapabilityChips.vue'
import CollectTaskPanel from './CollectTaskPanel.vue'
import AgentPicker from '../../agent-session/components/AgentPicker.vue'
import SessionHistoryDrawer from '../../agent-session/components/SessionHistoryDrawer.vue'
import KnowledgePicker from '../../knowledge-context/components/KnowledgePicker.vue'
import PromptQuickPicker from '../../prompt-center/components/PromptQuickPicker.vue'
import SkillPicker from '../../skill-picker/components/SkillPicker.vue'
import MarkdownBlock from './MarkdownBlock.vue'
import { casesFor } from '../../../api/caseCenter.js'

const savingDrafts = ref(false)
function proposal(text) {
  if (!text?.includes('"cases"')) return
  const chunks = [...text.matchAll(/```(?:json)?\s*([\s\S]*?)```/gi)].map(m => m[1])
  for (const chunk of [...chunks, text]) {
    try {
      const obj = JSON.parse(chunk)
      if (obj?.requirement && obj.version && Array.isArray(obj.cases) && obj.cases.length) return obj
    } catch { /* 仅识别完整的用例建议 */ }
  }
}
async function submitProposal(text) {
  const pid = projectStore.currentProjectId
  const data = proposal(text)
  if (!pid || !data || savingDrafts.value) return
  savingDrafts.value = true
  try {
    const r = await casesFor(pid, 'manual').propose(data)
    if (projectStore.currentProjectId !== pid) return
    if (!r.ok) throw new Error(r.message)
    ElMessage.success('新增 ' + r.data.added + ' 条待评审用例，已跳过重复项')
    if (props.showCollapse && chat.panelOpen) chat.togglePanel()
    openResult({view:'review',requirement:data.requirement})
  } catch (e) { ElMessage.error(e.message || '草稿保存失败') }
  finally { savingDrafts.value = false }
}

const props = defineProps({
  /** 面板形态下多一个收起按钮 */
  showCollapse: { type: Boolean, default: false },
  /** 输入框行数（面板窄一点，2 行够用） */
  rows: { type: Number, default: 3 },
})

const chat = useChatStore()
const sessionStore = useAgentSessionStore()
const projectStore = useCurrentProjectStore()
const router = useRouter()
const input = toRef(chat, 'draft')
const preparing = ref(false)
const listRef = ref(null)
const inputRef = ref(null)
const historyVisible = ref(false)

/* ---------------- /技能命令选择 ---------------- */

const projectSkills = ref([])     // 当前项目的技能（弹出面板时才拉）
const slashIndex = ref(0)         // 键盘上下选择的当前项
const slashDismissed = ref(false) // Esc 关掉面板后不再自动弹出（直到输入变化）

/** 正在输入 /命令：整个输入框还是「/xxx」且没敲空格 → 弹技能面板 */
const slashQuery = computed(() => {
  const m = /^\/([^\s]*)$/.exec(input.value)
  return m ? m[1] : null
})

const slashVisible = computed(
  () => slashQuery.value !== null && !chat.sending && !slashDismissed.value,
)

/** 技能作用域：默认对话 → 项目全部技能；选了智能体 → 只显示它绑定的技能 */
const scopedSkills = computed(() => {
  const bound = chat.currentAgent()?.skills
  // 没选智能体 / 智能体没带 skills 字段 → 全部
  if (!Array.isArray(bound)) return projectSkills.value
  return projectSkills.value.filter((s) => bound.includes(s.name))
})

/** 按已输入的 / 后缀过滤技能 */
const filteredSkills = computed(() => {
  const q = (slashQuery.value || '').toLowerCase()
  return scopedSkills.value.filter(
    (s) => !q || s.name.toLowerCase().includes(q),
  )
})

/** 面板空态文案：区分「项目没技能 / 智能体没绑定 / 没匹配上」 */
const slashEmptyText = computed(() => {
  if (filteredSkills.value.length) return ''
  if (!projectSkills.value.length) return '当前项目还没有可用技能，去「技能中心」创建'
  if (!scopedSkills.value.length) return '该智能体没有绑定技能，去「智能体中心」配置'
  return '没有匹配的技能'
})

async function loadProjectSkills() {
  const projectId = projectStore.currentProjectId || ''
  if (!projectId) {
    projectSkills.value = []
    return
  }
  try {
    const list = await skillApi.list(projectId)
    if (projectStore.currentProjectId === projectId) projectSkills.value = list || []
  } catch {
    projectSkills.value = []
  }
}

// 面板弹出时拉一次技能列表（技能中心可能刚改过，每次都重新拉）
watch(slashVisible, (visible) => {
  if (visible) {
    slashIndex.value = 0
    loadProjectSkills()
  }
})

// 输入变化后恢复自动弹出
watch(() => input.value, () => {
  slashDismissed.value = false
})

/** 选中一个技能：输入框变成「/技能名 」，光标回到输入框继续写需求 */
function pickSkill(skill) {
  input.value = `/${skill.name} `
  slashDismissed.value = false
  nextTick(() => inputRef.value?.focus())
}

/* ---------------- 键盘：/面板优先，其次 Enter 发送 ---------------- */

function onKeydown(e) {
  if (slashVisible.value && filteredSkills.value.length) {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      slashIndex.value = (slashIndex.value + 1) % filteredSkills.value.length
      return
    }
    if (e.key === 'ArrowUp') {
      e.preventDefault()
      slashIndex.value =
        (slashIndex.value - 1 + filteredSkills.value.length) % filteredSkills.value.length
      return
    }
    if (e.key === 'Enter' || e.key === 'Tab') {
      e.preventDefault()
      pickSkill(filteredSkills.value[slashIndex.value])
      return
    }
  }
  if (e.key === 'Escape' && slashVisible.value) {
    slashDismissed.value = true
    return
  }
  // 中文输入法选词的回车不发送
  if (e.isComposing || e.keyCode === 229) return
  if (e.key === 'Enter' && !e.shiftKey && !e.ctrlKey && !e.metaKey) {
    e.preventDefault()
    onSend()
  }
}

const starters = [
  { title: '查看需求覆盖情况', icon: 'DocumentChecked', text: '请用 AIQERequirements 检查当前项目的需求覆盖情况，区分未覆盖、待评审和已有正式用例的需求，并列出优先补测的场景。只分析，先不要写入。' },
  { title: '梳理需求和测试点', icon: 'EditPen', text: '请分析以下需求，指出需要确认的业务规则，按正常、异常和边界场景列出测试点。\n需求：' },
  { title: '设计接口测试用例', icon: 'Connection', text: '请根据以下接口说明，按优先级列出测试用例，包含请求参数、前置条件、预期响应和断言。\n接口说明：' },
  { title: '分析最近一次失败', icon: 'DataAnalysis', text: '请只读检查当前工作空间最近一次含失败或中断用例的自动化报告，列出失败步骤、日志证据和排查建议。找不到报告请说明，勿执行测试。' },
]
function insertStarter(text) {
  if (!input.value.includes(text)) input.value = input.value ? input.value + '\n' + text : text
  focusInput()
}

const workspaceName = computed(() => projectStore.currentProject?.name || '')

// 路径信息（工作目录 / 对话归档）默认折叠，点击「路径信息」展开
const pathExpanded = ref(false)

/**
 * 当前工作目录（完整路径）—— 文件工具的根目录
 *
 * 选了智能体也一样是**项目工作空间**（智能体带的是能力，不是工作目录）。
 * 后端回报的路径最准；还没发过消息时用当前项目的工作空间兜底。
 */
const workDir = computed(() => {
  return (
    chat.workspace ||
    projectStore.currentProject?.workspacePath ||
    sessionStore.current?.cwd ||
    ''
  )
})

/**
 * 对话归档目录（选了智能体才有）
 *
 * 后端回报的路径最准；没发过消息时用「项目工作空间 + 智能体相对目录」兜底拼一个。
 */
const recordDir = computed(() => {
  if (chat.recordDir) return chat.recordDir
  const ws = projectStore.currentProject?.workspacePath || ''
  const rel = chat.currentAgent()?.workspacePath || ''
  if (!ws || !rel) return ''
  const sep = ws.includes('\\') ? '\\' : '/'
  return ws.replace(/[\\/]+$/, '') + sep + rel.replace(/[\\/]+/g, sep)
})

/* ---------------- 智能体选择 ---------------- */

/** 当前选中的智能体（只读展示用） */
const selectedAgent = computed(() => chat.currentAgent())

/** 智能体自己绑了模型 → 顶部的模型下拉就不该再能改（以智能体的为准） */
const agentLocksModel = computed(
  () => !!(selectedAgent.value && selectedAgent.value.model),
)

/* ---------------- 滚动 ---------------- */

function scrollToBottom(force = false) {
  const el = listRef.value
  if (!el) return
  // 用户往上翻看历史时不要强行拽回底部
  const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 160
  if (!force && !nearBottom) return
  nextTick(() => {
    if (listRef.value) listRef.value.scrollTop = listRef.value.scrollHeight
  })
}

/* ---------------- 交互 ---------------- */

/**
 * 插完提示词后把焦点还给输入框，光标停在最后
 * （用户接着在提示词后面补充自己的话）
 */
function focusInput() {
  nextTick(() => {
    const el = inputRef.value?.textarea
    if (!el) return
    el.focus()
    const pos = el.value.length
    el.setSelectionRange(pos, pos)
  })
}

// ---------- 本轮启用的任务提示词（注入系统提示词） ----------
const injectedPrompts = toRef(chat, 'injectedPrompts')

/** 启用一条提示词 */
function addPrompt(p) {
  if (!p || !p.id) return
  if (injectedPrompts.value.some(x => x.id === p.id)) return
  injectedPrompts.value = [...injectedPrompts.value, p]
  chat.setPromptIds(injectedPrompts.value.map(x => x.id))
}

/** 移除一条提示词 */
function removePrompt(id) {
  injectedPrompts.value = injectedPrompts.value.filter(x => x.id !== id)
  chat.setPromptIds(injectedPrompts.value.map(x => x.id))
}

async function onSend() {
  const text = input.value.trim()
  if (!text || chat.sending || preparing.value || sessionStore.restoring || !chat.scope) return
  const scope = chat.scope
  preparing.value = true
  try {
    await sessionStore.ensureSession()
    if (scope !== chat.scope) return
    if (input.value.trim() === text) input.value = ''
    const err = await chat.send(text)
    if (scope !== chat.scope) return
    if (err) {
      if (!input.value) input.value = text
      await promptModelUnavailable(err)
    }
    scrollToBottom(true)
  } catch (e) {
    if (scope === chat.scope) {
      if (!input.value) input.value = text
      ElMessage.error(e?.message || '发送失败，请重试')
    }
  } finally {
    if (scope === chat.scope) preparing.value = false
  }
}
/**
 * 模型不可用（网关上没给这个模型配渠道）→ 直接弹窗告诉用户怎么办
 *
 * 光在气泡里显示一行报错不够 —— 用户不知道该干什么。
 * 这里直接给一条「去模型中心」的路。
 */
let modelErrorBoxOpen = false

async function promptModelUnavailable(msg) {
  if (modelErrorBoxOpen) return
  if (!/没有可用通道|model_not_found/.test(msg)) return
  modelErrorBoxOpen = true
  try {
    await ElMessageBox.alert(msg, '模型不可用', {
      confirmButtonText: '去模型中心',
      type: 'warning',
    })
    router.push('/model').catch(() => {})
  } catch {
    /* 用户点了取消 */
  } finally {
    modelErrorBoxOpen = false
  }
}

async function onNewSession() {
  try {
    await sessionStore.newSession()
    ElMessage.success('已新建会话，上下文已清空')
  } catch (e) {
    ElMessage.error(e?.message || '新建会话失败')
  }
}

/** 打开历史会话抽屉 */
function onOpenHistory() {
  historyVisible.value = true
}

// 新消息 / 逐字显示 → 跟着滚到底
watch(
  () => chat.messages.map((m) => `${m.id}:${m.shown}`).join(','),
  () => scrollToBottom(),
)

watch(() => chat.scope, () => {
  preparing.value = false
  historyVisible.value = false
  projectSkills.value = []
  if (slashVisible.value) loadProjectSkills()
})
watch(() => chat.focusRequest, focusInput)
watch(() => sessionStore.restoring, busy => {
  if (!busy) scrollToBottom(true)
})

onMounted(() => {
  chat.loadModels(true)
  if (chat.focusRequest && input.value) focusInput()
  scrollToBottom(true)
})
const operationLabels = {
  AIQERequirements: '查询需求与覆盖情况', AIQESaveRequirement: '保存需求草稿',
  AIQECases: '查询用例', AIQEProposeCases: '提交用例评审',
  AIQESaveAutomation: '保存自动化用例', AIQECreatePlan: '生成测试计划',
  AIQEPreviewSQL: '构造 SQL 预览', AIQEStudio: '查看测试资产', AIQECreateScenario: '生成场景', AIQERuns:'查看执行记录'
}
function openResult(ref) {
  const cases = {manual:'/cases',web:'/automation/web',app:'/automation/app',api:'/automation/api'}
  const paths = {requirements:'/requirements',review:'/cases/review',cases:cases[ref.kind],
    plan:'/workspace/automation-plan', database:'/database', scenarios:'/studio/scenarios', runs:'/studio/runs', points:'/requirement-review', resources:'/studio/resources'}
  const path = paths[ref.view]
  if (typeof path !== 'string' || !projectStore.currentProjectId) return
  const query = {fromChat:String(Date.now())}
  if (ref.requirement) query.requirement = ref.requirement
  if (ref.planId) query.planId = ref.planId
  if (ref.studioId) query.id = ref.studioId
  router.push({path,query})
}
function toolLabel(name) {
  if (!name) return '工具'
  const n = String(name)
  if (operationLabels[n]) return operationLabels[n]
  if (n.startsWith('mcp__')) return 'MCP · ' + n.slice(5).split('__').join(' / ')
  return n
}

/** 工具执行状态文案 */
function toolStateText(state) {
  if (state === 'running') return '执行中…'
  if (state === 'error') return '失败'
  if (state === 'unknown') return '结果未确认'
  return '完成'
}


</script>

<style scoped>
.chat-body-root {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

/* ============ 顶部 ============ */
.chat-header {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--bg-surface);
  backdrop-filter: blur(12px);
}

.chat-header-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.chat-header-right {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: none;
}

.chat-header-icon {
  font-size: 18px;
  color: var(--color-primary);
}

.chat-header-icon-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  color: var(--color-text-3);
  transition: color var(--transition), background var(--transition);
}

.chat-header-icon-btn:hover {
  color: var(--color-primary);
  background: var(--bg-hover);
}

.chat-header h1 {
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 0.5px;
  white-space: nowrap;
}

/* ============ 模型选择（输入栏左下角） ============ */
.model-select { width: 200px; flex: none; }

.model-select :deep(.el-select__placeholder),
.model-select :deep(.el-select__selected-item) {
  font-size: 12px;
}

/* 下拉项：名称 + 模型代码/接口类型 + 默认标记 */
.opt-name {
  margin-right: 8px;
  font-size: 13px;
  color: var(--color-text);
}

.opt-extra {
  float: right;
  margin-left: 16px;
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--color-text-3);
}

/* ============ 中间：消息列表 ============ */
.chat-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 12px 14px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--bg-surface);
  backdrop-filter: blur(12px);
  scroll-behavior: smooth;
}

.starter {
  display: flex; align-items: center; gap: 10px; width: min(100%, 300px);
  padding: 12px 14px; margin: 3px 0; background: var(--bg-surface-2);
  border-radius: var(--radius); border: 1px solid var(--color-border);
}
.starter:hover { background: var(--bg-hover); border-color: var(--color-border-glow); }
.starter .el-icon { color: var(--color-primary); }
.chat-empty {
  min-height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
}

.chat-empty-tip {
  margin: 6px 0;
  font-size: 12px;
  color: var(--color-text-3);
}

.msg-row {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
}

.msg-row-user {
  flex-direction: row-reverse;
}

.msg-avatar {
  flex: none;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  border: 1px solid var(--color-border);
  background: var(--bg-hover);
  color: var(--color-text-2);
}

.msg-row-user .msg-avatar {
  color: var(--color-primary);
  border-color: var(--color-border-glow);
}

.msg-main {
  min-width: 0;
  max-width: 86%;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.msg-row-user .msg-main {
  align-items: flex-end;
}

.msg-bubble {
  padding: 9px 12px;
  border-radius: var(--radius);
  border: 1px solid var(--color-border);
  background: var(--bg-surface-2);
  word-break: break-word;
  overflow-wrap: anywhere;
}

.bubble-user {
  background: linear-gradient(135deg, rgba(0, 212, 255, 0.16), rgba(14, 165, 233, 0.10));
  border-color: var(--color-border-glow);
}

.msg-text {
  white-space: pre-wrap;
  font-size: 13.5px;
  line-height: 1.7;
}

.msg-meta {
  font-size: 11px;
  color: var(--color-text-4);
  padding: 0 4px;
}

/* 思考中 */
.thinking {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 13px;
  color: var(--color-text-3);
}

.thinking-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--color-primary);
  animation: thinking-bounce 1.1s infinite ease-in-out;
}
.thinking-dot:nth-child(2) { animation-delay: 0.15s; }
.thinking-dot:nth-child(3) { animation-delay: 0.3s; }

.thinking-label {
  margin-left: 4px;
}

@keyframes thinking-bounce {
  0%, 60%, 100% { transform: translateY(0); opacity: 0.4; }
  30% { transform: translateY(-4px); opacity: 1; }
}

/* 逐字显示的光标 */
.typing-caret {
  display: inline-block;
  width: 7px;
  height: 14px;
  margin-left: 2px;
  vertical-align: text-bottom;
  background: var(--color-primary);
  animation: caret-blink 1s steps(2, start) infinite;
}

@keyframes caret-blink {
  to { visibility: hidden; }
}

/* ============ 底部：输入 ============ */
/* 能力 / 采集任务：两个胶囊并排一行 */
.chat-input-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}
.chat-input-bar {
  flex: none;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: #0f172a;
}

/* 输入区外壳：/技能 面板相对它定位 */
.chat-input-wrap {
  position: relative;
}

/* ============ /技能命令面板 ============ */
.slash-popover {
  position: absolute;
  bottom: calc(100% + 6px);
  left: 0;
  right: 0;
  z-index: 30;
  max-height: 240px;
  overflow-y: auto;
  padding: 6px;
  border: 1px solid var(--color-border-glow);
  border-radius: var(--radius-sm);
  background: #1e293b;
  box-shadow: 0 -8px 24px rgba(0, 0, 0, 0.4);
}

.slash-title {
  padding: 4px 8px 6px;
  font-size: 11px;
  color: var(--color-text-3);
  border-bottom: 1px solid var(--color-border);
  margin-bottom: 4px;
}

.slash-item {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 4px;
  cursor: pointer;
  min-width: 0;
}

.slash-item.active {
  background: rgba(0, 212, 255, 0.12);
}

.slash-name {
  flex: none;
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--color-primary);
}

.slash-desc {
  flex: 1;
  min-width: 0;
  font-size: 12px;
  color: var(--color-text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.slash-empty {
  padding: 10px 8px;
  font-size: 12px;
  color: var(--color-text-3);
  text-align: center;
}

/* ============ 智能体选择（对话页顶部） ============ */
.chat-agent-bar {
  flex: none;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 8px 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--bg-surface);
  backdrop-filter: blur(12px);
  min-width: 0;
}

/* 工作目录 / 对话归档目录（独占一行，面板窄的时候也不会挤爆） */
.chat-path-info {
  flex: 1 0 100%;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

/* 折叠开关：一行小按钮，点击展开/收起路径 */
.path-toggle {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  align-self: flex-start;
  padding: 2px 8px;
  margin-left: -8px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  font-size: 11px;
  font-family: inherit;
  color: var(--color-text-3);
  cursor: pointer;
  transition: var(--transition);
}
.path-toggle:hover {
  color: var(--color-text-2);
  background: var(--bg-surface-2);
}
.toggle-arrow { transition: transform 0.15s ease; }
.toggle-arrow.open { transform: rotate(180deg); }

.path-line {
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--color-text-3);
  word-break: break-all;
}

/* 输入文本框：纯色底（!important 压过 element-overrides.css 的全局强制背景） */
.chat-input-bar :deep(.el-textarea__inner) {
  background: #1e293b !important;
  border-radius: var(--radius-sm);
  transition: box-shadow 0.15s ease, background 0.15s ease;
}

.chat-input-bar :deep(.el-textarea__inner:focus) {
  box-shadow: 0 0 0 1px var(--color-primary) inset, 0 0 0 3px rgba(0, 212, 255, 0.15) !important;
}

/* 发送按钮：禁用态用实底暗色，替代 Element Plus 默认的半透明淡青效果 */
.chat-buttons :deep(.el-button--primary.is-disabled) {
  background: #233247 !important;
  background-image: none !important;
  border-color: transparent !important;
  color: #64748b !important;
  box-shadow: none !important;
  opacity: 1;
}

.chat-input-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap; /* 放不下就换行，不挤压重叠 */
  gap: 6px 10px;
  margin-top: 8px;
  min-width: 0;
}

/* 按钮/选择器都不收缩：窄面板下宁可换行也不让文字挤在一起 */
.chat-input-actions > * { flex: none; }

.chat-status {
  flex: 1;
  min-width: 0;
  text-align: right;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  color: var(--color-text-3);
}

.chat-buttons {
  display: flex;
  gap: 8px;
  margin-left: auto; /* 状态文字不占位（面板形态隐藏）或换行时，发送按钮仍靠右 */
}

/* ============ 面板形态：与顶栏 / 标签栏视觉对齐 ============ */
/* 顶部贴边、头部直角、配色与 .app-tabs 一致，避免和左侧内容区割裂 */
.chat-body-root.in-panel {
  gap: 0;
}

.chat-body-root.in-panel .chat-header {
  height: 40px;
  padding: 0 12px;
  border: none;
  border-bottom: 1px solid var(--color-border);
  border-radius: 0;
  background: rgba(2, 6, 23, 0.5);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}

/* 面板窄（420px）：模型下拉收窄，实际使用的模型名标签让位给下拉框 */
.chat-body-root.in-panel .model-select { width: 132px; }
.chat-body-root.in-panel .chat-header-left .el-tag { display: none; }
/* 面板窄：输入栏放不下快捷键提示，隐藏状态文字 */
.chat-body-root.in-panel .chat-status { display: none; }
/* 面板窄：知识库未选提示隐藏，给模型下拉和发送按钮让位（已选标签仍显示） */
.chat-body-root.in-panel :deep(.kb-hint) { display: none; }

/* 面板窄：智能体选择条贴边、通栏，去掉圆角 */
.chat-body-root.in-panel .chat-agent-bar {
  border: none;
  border-bottom: 1px solid var(--color-border);
  border-radius: 0;
  background: rgba(2, 6, 23, 0.5);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}

.chat-body-root.in-panel .chat-body {
  border: none;
  border-radius: 0;
  background: var(--bg-surface);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}

/* 面板形态：输入栏改直角、通栏贴底，避免圆角缺口透出面板底下的页面内容 */
.chat-body-root.in-panel .chat-input-bar {
  margin: 0;
  border: none;
  border-top: 1px solid var(--color-border);
  border-radius: 0;
}

/* 浅色主题：面板头部与浅色标签栏对齐 */
html[data-theme='light'] .chat-body-root.in-panel .chat-header {
  background: rgba(255, 255, 255, 0.5);
  border-bottom: 1px solid var(--color-border);
}

html[data-theme='light'] .chat-body-root.in-panel .chat-agent-bar {
  background: rgba(255, 255, 255, 0.5);
  border-bottom-color: rgba(15, 30, 60, 0.12);
}

/* 浅色主题：容器用浅底 */
html[data-theme='light'] .chat-header,
html[data-theme='light'] .chat-body {
  background: rgba(255, 255, 255, 0.92);
  border-color: rgba(15, 30, 60, 0.12);
}

html[data-theme='light'] .chat-agent-bar {
  background: rgba(255, 255, 255, 0.92);
  border-color: rgba(15, 30, 60, 0.12);
}

html[data-theme='light'] .chat-input-bar {
  background: #ffffff;
  border-color: rgba(15, 30, 60, 0.12);
}

/* 浅色主题：/技能 面板换浅底 */
html[data-theme='light'] .slash-popover {
  background: #ffffff;
  border-color: rgba(15, 30, 60, 0.12);
  box-shadow: 0 -8px 24px rgba(15, 30, 60, 0.14);
}

html[data-theme='light'] .slash-item.active {
  background: rgba(14, 165, 233, 0.10);
}

/* 浅色主题：输入文本框用纯色浅灰底，与白色容器区分 */
html[data-theme='light'] .chat-input-bar :deep(.el-textarea__inner) {
  background: #f1f5f9 !important;
}

/* 浅色主题：发送按钮禁用态实底浅灰 */
html[data-theme='light'] .chat-buttons :deep(.el-button--primary.is-disabled) {
  background: #e2e8f0 !important;
  color: #94a3b8 !important;
}

html[data-theme='light'] .bubble-user {
  background: linear-gradient(135deg, rgba(0, 212, 255, 0.18), rgba(14, 165, 233, 0.10));
}

html[data-theme='light'] .msg-avatar {
  background: rgba(15, 30, 60, 0.06);
}

/* ---------- 本轮启用的任务提示词 ---------- */
.prompt-chips {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 8px;
}
.prompt-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 8px;
  border-radius: 999px;
  font-size: 12px;
  line-height: 18px;
  color: var(--el-color-primary);
  background: var(--el-color-primary-light-9);
  border: 1px solid var(--el-color-primary-light-7);
}
.prompt-chip-close {
  border: none;
  background: transparent;
  cursor: pointer;
  color: inherit;
  font-size: 13px;
  line-height: 1;
  padding: 0;
}
.prompt-chip-close:hover {
  color: var(--el-color-danger);
}
.prompt-chip-tip {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
/* 工具执行轨迹：AI 正在跑什么 —— 长任务期间界面不再是死的 */
.tool-trail {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-bottom: 4px;
}
.tool-row {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--el-text-color-primary);
}
.tool-icon {
  font-size: 12px;
}
.tool-running .tool-icon {
  color: var(--el-color-primary);
}
.tool-success .tool-icon {
  color: var(--el-color-success);
}
.tool-error .tool-icon {
  color: var(--el-color-danger);
}
.tool-name {
  min-width:0;
  overflow-wrap:anywhere;
}
.tool-state {
  flex:none;
  font-size: 11px;
  color: var(--el-text-color-primary);
  opacity: 0.75;
}
</style>
