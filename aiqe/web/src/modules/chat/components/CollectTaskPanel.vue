<template>
  <div class="collect-tasks">
    <button class="ct-trigger" type="button" @click="open = !open">
      <el-icon><Box /></el-icon>
      <span>采集任务</span>
      <span v-if="runningCount" class="ct-badge">{{ runningCount }}</span>
      <span v-if="failedCount" class="ct-badge ct-badge-warn">{{ failedCount }}</span>
      <el-icon class="ct-arrow"><ArrowDown /></el-icon>
    </button>

    <!-- 浮层：绝对定位，不占聊天区布局 -->
    <div v-if="open" class="ct-pop">
      <div class="ct-infra">
        <span>Redis<span :class="infraClass('redis')">{{ infra.redis ? '在线' : '离线' }}</span></span>
        <span>MQ<span :class="infraClass('rabbitmq')">{{ infra.rabbitmq ? '在线' : '离线' }}</span></span>
        <span>MinIO<span :class="infraClass('minio')">{{ infra.minio ? '在线' : '离线' }}</span></span>
      </div>
      <div v-if="!visibleTasks.length" class="ct-empty">暂无采集任务</div>
      <div v-for="t in visibleTasks" :key="t.id" class="ct-row">
        <span class="ct-state" :class="'st-' + t.status">{{ stateText(t.status) }}</span>
        <span class="ct-mod">{{ t.moduleName || '采集' }}</span>
        <span class="ct-prog">{{ t.progress }}/{{ t.total }}</span>
        <span v-if="t.message" class="ct-msg" :title="t.message">{{ t.message }}</span>
        <el-button
          v-if="isRunning(t.status)"
          size="small"
          text
          type="danger"
          :loading="stoppingId === t.id"
          @click="stop(t.id)"
        >
          终止
        </el-button>
      </div>
      <div v-if="hiddenCount" class="ct-more">还有 {{ hiddenCount }} 条历史记录</div>
    </div>
  </div>
</template>

<script setup>
import { computed, onUnmounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { ArrowDown, Box } from '@element-plus/icons-vue'

import { collectTaskApi } from '../../../api/collectTask.js'
import { artifactApi } from '../../../api/artifact.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'

const projectStore = useCurrentProjectStore()
const tasks = ref([])
const stoppingId = ref('')
const infra = ref({ redis: false, rabbitmq: false, minio: false })
const open = ref(false)
let timer = null

const STATES = {
  queued: '排队中',
  running: '进行中',
  success: '已完成',
  failed: '失败',
  canceled: '已终止'
}

const runningCount = computed(() => tasks.value.filter((t) => isRunning(t.status)).length)
const failedCount = computed(() => tasks.value.filter((t) => t.status === 'failed').length)

// 进行中 / 失败 优先展示，其余（已完成）折叠成一行计数
const visibleTasks = computed(() => {
  const active = tasks.value.filter((t) => isRunning(t.status) || t.status === 'failed')
  const done = tasks.value.filter((t) => !isRunning(t.status) && t.status !== 'failed')
  return [...active, ...done].slice(0, 6)
})
const hiddenCount = computed(() => Math.max(0, tasks.value.length - visibleTasks.value.length))

function stateText(s) {
  return STATES[s] || s || ''
}

function isRunning(s) {
  return s === 'queued' || s === 'running'
}

function infraClass(key) {
  return infra.value[key] ? 'ok' : 'off'
}

async function refresh() {
  const projectId = projectStore.currentProjectId
  if (!projectId) return
  try {
    const list = await collectTaskApi.list(projectId, 8)
    tasks.value = Array.isArray(list) ? list : []
  } catch (e) {
    // 静默：任务面板不能因为接口抖动就打扰用户
  }
  try {
    const h = await artifactApi.infraHealth()
    if (h) infra.value = h
  } catch (e) {
    // 静默
  }
}

async function stop(id) {
  const projectId = projectStore.currentProjectId
  stoppingId.value = id
  try {
    const r = await collectTaskApi.stop(projectId, id)
    if (r.ok) ElMessage.success('已请求终止')
    else ElMessage.warning(r.message || '任务不在运行中')
  } catch (e) {
    ElMessage.error(e?.message || '终止失败')
  } finally {
    stoppingId.value = ''
    refresh()
  }
}

function start() {
  refresh()
  timer = setInterval(refresh, 5000)
}

function stopTimer() {
  if (timer) clearInterval(timer)
  timer = null
}

onUnmounted(stopTimer)
start()
</script>

<style scoped>
.collect-tasks {
  position: relative;
  display: inline-flex;
  margin-bottom: 6px;
}
.ct-trigger {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  font-size: 11px;
  color: var(--el-text-color-primary);
  background: transparent;
  border: 1px solid var(--el-border-color);
  border-radius: 12px;
  cursor: pointer;
}
.ct-trigger:hover {
  border-color: var(--el-color-primary);
}
.ct-badge {
  min-width: 14px;
  padding: 0 4px;
  border-radius: 7px;
  background: var(--el-color-primary);
  color: #fff;
  font-size: 10px;
  line-height: 14px;
  text-align: center;
}
.ct-badge-warn {
  background: var(--el-color-danger);
}
.ct-arrow {
  font-size: 10px;
  opacity: 0.6;
}
/* 浮层：向上弹出，不占聊天区 */
.ct-pop {
  position: absolute;
  bottom: calc(100% + 6px);
  left: 0;
  z-index: 20;
  width: 420px;
  max-width: 70vw;
  padding: 10px 12px;
  background: var(--el-bg-color-overlay);
  border: 1px solid var(--el-border-color);
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.16);
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 12px;
  color: var(--el-text-color-primary);
}
.ct-infra {
  display: flex;
  gap: 12px;
  font-size: 11px;
  opacity: 0.85;
}
.ct-infra .ok {
  color: var(--el-color-success);
  margin-left: 2px;
}
.ct-infra .off {
  color: var(--el-color-danger);
  margin-left: 2px;
}
.ct-empty {
  font-size: 12px;
  opacity: 0.7;
}
.ct-row {
  display: flex;
  align-items: center;
  gap: 6px;
}
.ct-state {
  font-weight: 600;
}
.st-running,
.st-queued {
  color: var(--el-color-primary);
}
.st-success {
  color: var(--el-color-success);
}
.st-failed {
  color: var(--el-color-danger);
}
.st-canceled {
  opacity: 0.7;
}
.ct-mod,
.ct-prog,
.ct-msg {
  opacity: 0.85;
}
.ct-msg {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ct-more {
  font-size: 11px;
  opacity: 0.65;
}
</style>