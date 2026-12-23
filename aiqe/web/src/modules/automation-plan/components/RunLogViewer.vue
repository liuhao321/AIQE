<template>
  <div class="run-log">
    <div class="run-log-toolbar">
      <div class="run-status" :class="statusCls">
        <el-icon><Loading v-if="active" /><CircleCheck v-else-if="status === 'completed'" /><CircleClose v-else /></el-icon>
        <span>{{ statusLabel }}</span>
        <span class="run-meta" v-if="durationLabel">· {{ durationLabel }}</span>
        <span class="run-meta" v-if="logBytes > 0">· {{ logBytes }} bytes</span>
      </div>
      <span class="grow" />
      <el-button v-if="active" size="small" type="danger" plain :icon="CircleClose" @click="onCancel">取消执行</el-button>
      <el-button size="small" :icon="CopyDocument" @click="onCopyLog">复制日志</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div v-else-if="status === 'queued'" class="queue-notice" role="status">等待执行器接单，开始后将自动显示日志。可关闭此窗口，稍后从计划卡片查看日志。</div>
    <div v-show="logText || status !== 'queued'" ref="logBoxRef" class="run-log-body">
      <pre>{{ logText }}</pre>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Loading, CircleCheck, CircleClose, CopyDocument,
} from '@element-plus/icons-vue'
import { automationPlanApi } from '../../../api/automation-plan.js'

const props = defineProps({
  projectId: { type: String, required: true },
  planId: { type: String, required: true },
  runId: { type: String, required: true },
  /** 初始状态（来自启动接口的返回） */
  initialStatus: { type: String, default: 'running' },
})
const emit = defineEmits(['finished', 'status-change'])

const status = ref(props.initialStatus)
const exitCode = ref(null)
const logText = ref('')
const logBytes = ref(0)
const startedAt = ref(Date.now())
const endedAt = ref(null)
const logBoxRef = ref(null)

const active = computed(() => ['queued', 'running'].includes(status.value))
const error = ref('')
const now = ref(Date.now())
const controller = new AbortController()
let streaming = false
let attempted = false
let stopped = false
let polling = false
let pollHandle = null
let tickHandle = null

const statusLabel = computed(() => {
  if (status.value === 'queued') return '排队中'
  if (status.value === 'running') return '执行中'
  if (status.value === 'completed') return '已完成'
  if (status.value === 'failed') return '失败'
  if (status.value === 'cancelled') return '已取消'
  return status.value
})
const statusCls = computed(() => `is-${status.value}`)

const durationLabel = computed(() => {
  const end = endedAt.value || (active.value ? now.value : null)
  if (!end) return ''
  const ms = Math.max(0, end - startedAt.value)
  if (ms < 1000) return `${ms} ms`
  const sec = (ms / 1000).toFixed(1)
  return `${sec} s`
})

function scrollToBottom() {
  nextTick(() => {
    if (logBoxRef.value) logBoxRef.value.scrollTop = logBoxRef.value.scrollHeight
  })
}

async function followLog() {
  attempted = streaming = true
  try {
    const r = await automationPlanApi.streamLogs(props.projectId, props.planId, props.runId, controller.signal)
    if (!r.ok || !r.data || stopped) return
    const reader = r.data.pipeThrough(new TextDecoderStream()).getReader()
    let buffer = ''
    while (!stopped) {
      const { value, done } = await reader.read()
      if (done || stopped) break
      buffer += value
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop()
      for (const frame of frames) {
        const chunk = frame.split(/\r?\n/).filter(s => s.startsWith('data:'))
          .map(s => s.replace(/^data: ?/, '')).join('\n')
        if (chunk === '[DONE]' || chunk.startsWith('[ERROR]')) return
        logText.value += chunk
      }
      scrollToBottom()
    }
  } catch {
    // 连接中断时，继续通过状态与日志文件接口同步。
  } finally {
    streaming = false
  }
}

function stopStream() {
  stopped = true
  controller.abort()
  clearInterval(pollHandle)
  clearInterval(tickHandle)
}

function startStream() {
  pollHandle = setInterval(refreshStatus, 2500)
  tickHandle = setInterval(() => { now.value = Date.now() }, 500)
  refreshStatus()
}

async function refreshStatus() {
  if (polling || stopped) return
  polling = true
  try {
    const r = await automationPlanApi.getRunStatus(props.projectId, props.planId, props.runId)
    if (stopped) return
    if (!r.ok) {
      error.value = r.message || '无法读取执行状态'
      return
    }
    const d = r.data
    error.value = d.error || ''
    if (status.value !== d.status && d.status === 'running') emit('status-change', d.status)
    status.value = d.status
    exitCode.value = d.exitCode
    startedAt.value = d.startedAt || startedAt.value
    endedAt.value = d.endedAt || null
    const changed = logBytes.value !== d.logBytes
    logBytes.value = d.logBytes || 0
    if (status.value === 'queued') return
    if (active.value && !attempted && logBytes.value) followLog()
    if (!active.value || (!streaming && (changed || !logText.value) && logBytes.value)) {
      if (!active.value) controller.abort()
      const lr = await automationPlanApi.getRunLog(props.projectId, props.planId, props.runId)
      if (stopped) return
      if (lr.ok) {
        logText.value = lr.data
        scrollToBottom()
      } else error.value ||= '日志获取失败，请在执行详情中重试。'
    }
    if (!active.value) {
      stopStream()
      emit('finished', { status: status.value, exitCode: exitCode.value })
    }
  } catch {
    if (!stopped) error.value = '连接中断，正在重新获取执行状态。'
  } finally {
    polling = false
  }
}

async function onCancel() {
  try {
    await ElMessageBox.confirm('确定要取消这次执行吗？', '取消执行', {
      confirmButtonText: '取消执行', cancelButtonText: '返回', type: 'warning',
    })
  } catch { return }
  const r = await automationPlanApi.cancelRun(props.projectId, props.planId, props.runId)
  if (r.ok) {
    ElMessage.success('已请求取消，等待执行器确认')
    refreshStatus()
  }
  else ElMessage.error(r.message || '终止失败')
}

async function onCopyLog() {
  try {
    await navigator.clipboard.writeText(logText.value)
    ElMessage.success('已复制日志')
  } catch {
    ElMessage.warning('复制失败')
  }
}

onMounted(startStream)
onBeforeUnmount(stopStream)
</script>

<style scoped>
.run-log {
  display: flex; flex-direction: column;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  overflow: hidden;
  max-height: 65vh;
}
.queue-notice {
  padding: 16px 12px;
  color: var(--color-text-2);
  font-size: 13px;
  line-height: 1.7;
}
.run-log-toolbar {
  flex-wrap: wrap;
  flex-shrink: 0;
  display: flex; align-items: center; gap: 8px;
  padding: 8px 12px;
  background: rgba(15, 23, 42, 0.5);
  border-bottom: 1px solid var(--color-border);
}
html[data-theme="light"] .run-log-toolbar { background: rgba(248, 250, 252, 0.8); }
.run-log-toolbar .grow { flex: 1; }

.run-status {
  display: flex; align-items: center; gap: 6px;
  font-size: 13px; font-weight: 600;
}
.run-status.is-queued { color: var(--color-warning); }
.run-status.is-running { color: var(--color-primary); }
.run-status.is-completed { color: #10b981; }
.run-status.is-failed { color: var(--el-color-danger); }
.run-status.is-cancelled { color: var(--color-text-3); }
.run-status .run-meta {
  font-weight: 400; font-size: 12px; color: var(--color-text-3);
  margin-left: 4px;
  font-family: var(--font-mono);
}

.run-log-body {
  flex: 1 1 auto; min-height: 0;
  background: #020617;
  color: #e2e8f0;
  overflow: auto;
  padding: 10px 14px;
}
.run-log-body pre {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-all;
}
/* 浅色主题全局规则会强制黑字，淹没深色终端背景上的日志文本 — 用更高优先级恢复浅色文字 */
html[data-theme="light"] body .run-log .run-log-body,
html[data-theme="light"] body .run-log .run-log-body pre {
  color: #e2e8f0 !important;
  -webkit-text-fill-color: #e2e8f0 !important;
}
</style>
