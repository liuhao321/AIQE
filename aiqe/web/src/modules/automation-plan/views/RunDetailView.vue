<template>
  <div class="page-container">
    <div v-if="!currentProjectId" class="empty-tip">
      <el-empty description="请先到「项目列表」选择一个当前项目" />
    </div>

    <template v-else>
      <div class="toolbar-row">
        <el-button :icon="ArrowLeft" @click="goBack">返回执行记录</el-button>
        <span class="title-text">
          <el-icon><Memo /></el-icon>
          <span>执行记录 ·</span>
          <code class="code-cell">{{ planId }}</code>
          <span>·</span>
          <code class="code-cell">{{ runId }}</code>
        </span>
        <span class="grow" />
        <el-tag :type="statusTag(runningStatus).type" size="small" :effect="(runningStatus) === 'running' ? 'dark' : 'plain'">
          {{ statusTag(runningStatus).label }}
        </el-tag>
      </div>

      <div v-if="loading && !detail" class="loading-block" v-loading="true" style="height: 60vh;" />

      <template v-else-if="detail">
        <!-- 元信息 -->
        <div class="meta-card">
          <el-descriptions :column="3" border>
            <el-descriptions-item label="开始时间">{{ formatTime(detail.startedAt) }}</el-descriptions-item>
            <el-descriptions-item label="结束时间">{{ formatTime(detail.endedAt) }}</el-descriptions-item>
            <el-descriptions-item label="耗时">{{ formatDuration(detail.durationMs) }}</el-descriptions-item>
            <el-descriptions-item label="退出码">{{ detail.exitCode ?? '-' }}</el-descriptions-item>
            <el-descriptions-item label="编排结果">
              <el-tag v-if="detail.failedFlowCount" type="danger" size="small" effect="plain">
                失败 {{ detail.failedFlowCount }} / {{ detail.flowCount }}
              </el-tag>
              <el-tag v-else-if="detail.passedFlowCount" type="success" size="small" effect="plain">
                通过 {{ detail.passedFlowCount }} / {{ detail.flowCount }}
              </el-tag>
              <el-tag v-else size="small" effect="plain">—</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="skills 目录">{{ detail.skillsDir || '-' }}</el-descriptions-item>
            <el-descriptions-item label="完整命令" :span="3">
              <pre class="cmd-pre">{{ detail.command }}</pre>
            </el-descriptions-item>
            <el-descriptions-item v-if="detail.error" label="错误信息" :span="3">
              <span class="err-text">{{ detail.error }}</span>
            </el-descriptions-item>
          </el-descriptions>
        </div>

        <!-- 实时日志（如果还在跑）-->
        <div v-if="runningStatus === 'running' || runningStatus === 'queued'" class="log-card">
          <div class="log-card-header">
            <el-icon><Loading /></el-icon>
            <span>实时日志</span>
          </div>
          <RunLogViewer
            v-if="runId"
            :project-id="currentProjectId"
            :plan-id="planId"
            :run-id="runId"
            :initial-status="runningStatus || detail.status"
            @status-change="runningStatus = $event"
            @finished="onLogFinished"
          />
        </div>

        <!-- Per-flow 状态 -->
        <div v-if="detail.flows.length || !['queued', 'running'].includes(runningStatus)" class="flows-card">
          <div class="flows-card-header">
            <el-icon><Connection /></el-icon>
            <span>编排执行状态（{{ detail.flows.length }} 个）</span>
          </div>
          <el-table v-if="detail.flows.length" :data="detail.flows" stripe border>
            <el-table-column prop="index" label="序号" width="70" align="center" />
            <el-table-column label="状态" width="100" align="center">
              <template #default="{ row }">
                <el-tag :type="flowStatusTag(row.status).type" size="small" effect="plain">
                  {{ flowStatusTag(row.status).label }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="错误" min-width="200">
              <template #default="{ row }">
                <span v-if="row.error" class="err-text">{{ row.error }}</span>
                <span v-else class="muted">—</span>
              </template>
            </el-table-column>
          </el-table>
          <el-empty v-else description="日志中没有可识别的编排结果" />
        </div>

        <!-- 完整日志 -->
        <div v-if="!['running', 'queued'].includes(runningStatus)" class="log-card">
          <div class="log-card-header">
            <el-icon><Document /></el-icon>
            <span>完整日志</span>
            <span class="grow" />
            <el-button size="small" :icon="CopyDocument" @click="onCopyFullLog">复制</el-button>
          </div>
          <pre class="full-log">{{ fullLogText }}</pre>
        </div>
      </template>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { automationPlanApi } from '../../../api/automation-plan.js'
import RunLogViewer from '../components/RunLogViewer.vue'
import {
  ArrowLeft, Memo, Loading, Connection, Document, CopyDocument,
} from '@element-plus/icons-vue'

const router = useRouter()
const route = useRoute()
const projectStore = useCurrentProjectStore()
const currentProjectId = computed(() => projectStore.currentProjectId || '')

const planId = computed(() => String(route.params.planId || ''))
const runId = computed(() => String(route.params.runId || ''))

const detail = ref(null)
const loading = ref(false)
const runningStatus = ref('running')   // 实时状态（启动后默认 running）
let requestId = 0
const fullLogText = ref('')

async function loadDetail() {
  const id = ++requestId
  if (!currentProjectId.value || !planId.value || !runId.value) {
    loading.value = false
    return
  }
  loading.value = true
  try {
    const r = await automationPlanApi.getRun(currentProjectId.value, planId.value, runId.value)
    if (id !== requestId) return
    if (!r.ok) { ElMessage.error(r.message || '读取失败'); return }
    detail.value = r.data
    runningStatus.value = r.data.status
    if (['queued', 'running'].includes(runningStatus.value)) return
    // 拉完整日志
    const lr = await automationPlanApi.getRunLog(currentProjectId.value, planId.value, runId.value)
    if (id !== requestId) return
    if (typeof lr === 'string') fullLogText.value = lr
    else if (lr?.ok && typeof lr.data === 'string') fullLogText.value = lr.data
  } catch (e) {
    if (id === requestId) ElMessage.error(e?.message || '读取失败')
  } finally {
    if (id === requestId) loading.value = false
  }
}

function onLogFinished(payload) {
  runningStatus.value = payload.status
  loadDetail()  // 拉完整 meta + 完整日志
}

function statusTag(s) {
  if (s === 'completed') return { type: 'success', label: '通过' }
  if (s === 'failed') return { type: 'danger', label: '失败' }
  if (s === 'queued') return { type: 'info', label: '排队中' }
  if (s === 'running') return { type: 'warning', label: '执行中' }
  if (s === 'cancelled') return { type: 'info', label: '已取消' }
  return { type: 'info', label: s || '未知' }
}
function flowStatusTag(s) {
  if (s === 'passed') return { type: 'success', label: '通过' }
  if (s === 'failed') return { type: 'danger', label: '失败' }
  if (s === 'skipped') return { type: 'info', label: '跳过' }
  return { type: 'warning', label: s || '运行中' }
}

function formatTime(ms) {
  if (!ms) return '-'
  const d = new Date(ms)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}
function formatDuration(ms) {
  if (ms == null) return '-'
  if (ms < 1000) return `${ms} ms`
  return `${(ms / 1000).toFixed(1)} s`
}

async function onCopyFullLog() {
  try {
    await navigator.clipboard.writeText(fullLogText.value)
    ElMessage.success('已复制完整日志')
  } catch {
    ElMessage.warning('复制失败')
  }
}

function goBack() {
  // 执行记录列表页已移除，返回来源页（计划页）
  router.back()
}

watch(
  [currentProjectId, planId, runId],
  () => {
    detail.value = null
    fullLogText.value = ''
    runningStatus.value = ''
    loadDetail()
  },
  { immediate: true }
)
</script>

<style scoped>
.toolbar-row {
  display: flex; align-items: center; gap: 12px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}
.title-text {
  display: flex; align-items: center; gap: 6px;
  color: var(--color-text);
  font-size: 14px;
  font-weight: 500;
}
.toolbar-row .grow { flex: 1; }
.empty-tip { padding: 60px 0; text-align: center; }
.loading-block { background: var(--bg-surface); border-radius: var(--radius); }

.meta-card,
.flows-card,
.log-card {
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  padding: 14px 16px;
  margin-bottom: 12px;
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}
.flows-card-header,
.log-card-header {
  display: flex; align-items: center; gap: 8px;
  font-size: 14px; font-weight: 600;
  color: var(--color-text);
  padding-bottom: 8px;
  margin-bottom: 10px;
  border-bottom: 1px solid var(--color-border);
}
.flows-card-header .el-icon,
.log-card-header .el-icon { color: var(--color-primary); }
.flows-card-header .grow,
.log-card-header .grow { flex: 1; }

.code-cell {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--color-primary);
  background: rgba(0, 212, 255, 0.06);
  padding: 1px 6px;
  border-radius: 3px;
}

.cmd-pre {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--color-text-2);
  white-space: pre-wrap;
  word-break: break-all;
  line-height: 1.5;
}
.full-log {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 12px;
  color: #e2e8f0;
  background: #020617;
  padding: 12px 14px;
  border-radius: var(--radius-sm);
  max-height: 500px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
  line-height: 1.55;
}
/* 浅色主题全局强制黑字会淹没深色日志块文本 — 用更高优先级恢复浅色文字 */
html[data-theme="light"] body .full-log {
  color: #e2e8f0 !important;
  -webkit-text-fill-color: #e2e8f0 !important;
}

.err-text {
  color: var(--el-color-danger);
  font-family: var(--font-mono);
  font-size: 12px;
}
.muted { color: var(--color-text-3); }
</style>