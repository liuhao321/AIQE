<template>
  <div class="run-log">
    <div class="run-log-toolbar">
      <div class="run-status" :class="statusCls">
        <el-icon><Loading v-if="status === 'running'" /><CircleCheck v-else-if="status === 'completed'" /><CircleClose v-else /></el-icon>
        <span>{{ statusLabel }}</span>
        <span class="run-meta" v-if="durationLabel">· {{ durationLabel }}</span>
        <span class="run-meta" v-if="logBytes > 0">· {{ logBytes }} bytes</span>
      </div>
      <span class="grow" />
      <el-button v-if="status === 'running'" size="small" type="danger" plain :icon="CircleClose" @click="onCancel">取消执行</el-button>
      <el-button size="small" :icon="CopyDocument" @click="onCopyLog">复制日志</el-button>
    </div>
    <div ref="logBoxRef" class="run-log-body" v-loading="false">
      <pre>{{ logText }}</pre>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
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
const emit = defineEmits(['finished'])

const status = ref(props.initialStatus)
const exitCode = ref(null)
const logText = ref('')
const logBytes = ref(0)
const startedAt = ref(Date.now())
const endedAt = ref(null)
const logBoxRef = ref(null)

let es = null
let pollHandle = null
let tickHandle = null

const statusLabel = computed(() => {
  if (status.value === 'running') return '执行中'
  if (status.value === 'completed') return '已完成'
  if (status.value === 'failed') return '失败'
  if (status.value === 'cancelled') return '已取消'
  return status.value
})
const statusCls = computed(() => `is-${status.value}`)

const durationLabel = computed(() => {
  const end = endedAt.value || (status.value === 'running' ? Date.now() : null)
  if (!end) return ''
  const ms = end - startedAt.value
  if (ms < 1000) return `${ms} ms`
  const sec = (ms / 1000).toFixed(1)
  return `${sec} s`
})

function scrollToBottom() {
  nextTick(() => {
    if (logBoxRef.value) logBoxRef.value.scrollTop = logBoxRef.value.scrollHeight
  })
}

function startStream() {
  // SSE
  try {
    es = new EventSource(automationPlanApi.streamUrl(props.projectId, props.planId, props.runId))
    es.onmessage = (ev) => {
      if (!ev.data) return
      if (ev.data === '[DONE]') {
        es?.close()
        es = null
        refreshStatus()
        return
      }
      if (ev.data.startsWith('[ERROR]')) {
        ElMessage.warning(ev.data)
        return
      }
      logText.value += ev.data
      logBytes.value = new Blob([logText.value]).size
      scrollToBottom()
    }
    es.onerror = () => {
      es?.close()
      es = null
      // 失败时也拉一次最终状态
      refreshStatus()
    }
  } catch (e) {
    ElMessage.error(`SSE 连接失败：${e?.message || e}`)
  }
  // 轮询 status（兜底，万一 SSE 中断也能拿到最终状态）
  pollHandle = setInterval(refreshStatus, 3000)
  // 立即拉一次
  refreshStatus()
  // 持续刷新 duration 显示
  tickHandle = setInterval(() => { /* trigger reactivity */ }, 500)
}

async function refreshStatus() {
  const r = await automationPlanApi.getRunStatus(props.projectId, props.planId, props.runId)
  if (!r.ok) return
  const d = r.data
  status.value = d.status
  exitCode.value = d.exitCode
  if (d.startedAt) startedAt.value = d.startedAt
  if (d.endedAt) endedAt.value = d.endedAt
  if (typeof d.logBytes === 'number') logBytes.value = d.logBytes
  if (status.value !== 'running') {
    // 拉一次完整日志（确保不丢）
    if (pollHandle) { clearInterval(pollHandle); pollHandle = null }
    if (tickHandle) { clearInterval(tickHandle); tickHandle = null }
    if (!logText.value || logText.value.length < logBytes.value) {
      const lr = await automationPlanApi.getRunLog(props.projectId, props.planId, props.runId)
      if (typeof lr === 'string') logText.value = lr
      else if (lr?.ok && typeof lr.data === 'string') logText.value = lr.data
    }
    emit('finished', { status: status.value, exitCode: exitCode.value })
  }
}

async function onCancel() {
  try {
    await ElMessageBox.confirm('确定要取消这次执行吗？', '取消执行', {
      confirmButtonText: '取消执行', cancelButtonText: '返回', type: 'warning',
    })
  } catch { return }
  const r = await automationPlanApi.cancelRun(props.projectId, props.planId, props.runId)
  if (r.ok) ElMessage.success('已终止')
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
onBeforeUnmount(() => {
  es?.close()
  if (pollHandle) clearInterval(pollHandle)
  if (tickHandle) clearInterval(tickHandle)
})
</script>

<style scoped>
.run-log {
  display: flex; flex-direction: column;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  overflow: hidden;
  height: 100%;
}
.run-log-toolbar {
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
  flex: 1; min-height: 0;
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