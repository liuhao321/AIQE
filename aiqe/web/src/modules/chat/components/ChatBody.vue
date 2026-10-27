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
        <!-- 模型选择：用「模型中心」里配置的模型 -->
        <el-select
          v-model="chat.modelId"
          class="model-select"
          size="small"
          :loading="chat.loadingModels"
          :disabled="chat.sending || !chat.models.length"
          :placeholder="chat.models.length ? '选择模型' : '模型中心未配置'"
          @change="chat.setModel"
        >
          <el-option v-for="m in chat.models" :key="m.id" :label="m.name" :value="m.id">
            <span class="opt-name">{{ m.name }}</span>
            <span class="opt-extra">{{ m.modelCode }} · {{ m.providerLabel }}</span>
            <el-tag v-if="m.isDefault" size="small" type="warning" effect="plain">默认</el-tag>
          </el-option>
        </el-select>

        <el-tooltip content="新会话（清空上下文）" placement="bottom">
          <el-button size="small" plain :icon="Delete" :disabled="!chat.messages.length" @click="onNewSession">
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

    <!-- ==================== 中间：消息列表 ==================== -->
    <div class="chat-body" ref="listRef">
      <div v-if="!chat.messages.length" class="chat-empty">
        <el-empty description="发一句话，开始和 AI 对话" :image-size="90" />
        <p class="chat-empty-tip">例如：帮我写一个登录接口的测试用例</p>
        <p v-if="workspaceName" class="chat-empty-tip">
          已绑定工作空间：{{ workspaceName }}
        </p>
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
          <div class="msg-meta">
            {{ m.role === 'user' ? '我' : 'AI 助手' }} · {{ m.time }}
          </div>
        </div>
      </div>
    </div>

    <!-- ==================== 底部：输入 ==================== -->
    <footer class="chat-input-bar">
      <el-input
        v-model="input"
        type="textarea"
        :rows="rows"
        resize="none"
        :disabled="chat.sending"
        placeholder="输入你的问题…"
        @keydown.enter.exact.prevent="onSend"
      />
      <div class="chat-input-actions">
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
            :disabled="!input.trim()"
            @click="onSend"
          >
            发送
          </el-button>
        </div>
      </div>
    </footer>
  </div>
</template>

<script setup>
import { ref, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { ChatDotRound, Cpu, DArrowRight, Delete, Promotion, User } from '@element-plus/icons-vue'

import { useChatStore } from '../../../stores/chat.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import MarkdownBlock from './MarkdownBlock.vue'

const props = defineProps({
  /** 面板形态下多一个收起按钮 */
  showCollapse: { type: Boolean, default: false },
  /** 输入框行数（面板窄一点，2 行够用） */
  rows: { type: Number, default: 3 },
})

const chat = useChatStore()
const projectStore = useCurrentProjectStore()
const input = ref('')
const listRef = ref(null)

const workspaceName = computed(() => projectStore.currentProject?.name || '')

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

async function onSend() {
  const text = input.value.trim()
  if (!text || chat.sending) return
  input.value = ''
  await chat.send(text)
  scrollToBottom(true)
}

async function onNewSession() {
  await chat.newSession()
  ElMessage.success('已新建会话，上下文已清空')
}

// 新消息 / 逐字显示 → 跟着滚到底
watch(
  () => chat.messages.map((m) => `${m.id}:${m.shown}`).join(','),
  () => scrollToBottom(),
)

onMounted(() => {
  chat.restore()
  // 拉模型中心的可用模型（force=true：模型中心可能刚改过）
  chat.loadModels(true)
  scrollToBottom(true)
})

onUnmounted(() => {
  chat.persist()
})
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

/* ============ 模型选择 ============ */
.model-select { width: 190px; }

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

.chat-empty {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
}

.chat-empty-tip {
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
.chat-input-bar {
  flex: none;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: #0f172a;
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
  justify-content: space-between;
  gap: 12px;
  margin-top: 8px;
}

.chat-status {
  font-size: 12px;
  color: var(--color-text-3);
}

.chat-buttons {
  display: flex;
  gap: 8px;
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

/* 浅色主题：容器用浅底 */
html[data-theme='light'] .chat-header,
html[data-theme='light'] .chat-body {
  background: rgba(255, 255, 255, 0.92);
  border-color: rgba(15, 30, 60, 0.12);
}

html[data-theme='light'] .chat-input-bar {
  background: #ffffff;
  border-color: rgba(15, 30, 60, 0.12);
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
</style>
