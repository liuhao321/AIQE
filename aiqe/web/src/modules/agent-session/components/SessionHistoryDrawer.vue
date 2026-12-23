<!--
  components/SessionHistoryDrawer.vue — 历史会话列表

  数据来自后端 `agent_sessions` 表：标题 / 会话类型 / 创建时间 / 状态 / 所属智能体。
  点一条 → 恢复该会话（加载它的 acp_session_id 与工作空间，继续对话）。
-->
<template>
  <el-drawer
    :model-value="visible"
    title="历史会话"
    size="440px"
    direction="rtl"
    @update:model-value="(v) => emit('update:visible', v)"
    @open="onOpen"
  >
    <template #header>
      <div class="drawer-header">
        <span class="drawer-title">历史会话</span>
        <el-button size="small" text :icon="Refresh" @click="reload">刷新</el-button>
      </div>
    </template>

    <div v-loading="sessionStore.loading" class="history-list">
      <el-empty v-if="!sessionStore.sessions.length" description="还没有会话记录" />

      <div
        v-for="s in sessionStore.sessions"
        :key="s.id"
        class="history-item"
        :class="{ active: isCurrent(s) }"
        @click="onRestore(s)"
      >
        <div class="item-head">
          <span class="item-title">{{ s.title || '新会话' }}</span>
          <el-tag size="small" :type="statusType(s.status)" effect="plain">
            {{ statusText(s.status) }}
          </el-tag>
        </div>

        <div class="item-meta">
          <el-tag size="small" effect="plain">{{ s.sessionType || '默认对话' }}</el-tag>
          <span class="item-agent">{{ s.agentName || '默认对话' }}</span>
          <span class="item-time">{{ formatTime(s.createdAt) }}</span>
        </div>

        <!-- 归档目录（智能体会话）或工作目录（默认对话） -->
        <div v-if="s.recordDir || s.cwd" class="item-cwd" :title="s.recordDir || s.cwd">
          {{ shortPath(s.recordDir || s.cwd) }}
        </div>

        <div class="item-actions">
          <el-button
            v-if="s.status === 'running'"
            size="small"
            text
            @click.stop="onStop(s)"
          >
            停止
          </el-button>
          <el-button size="small" text @click.stop="onDelete(s)">删除</el-button>
        </div>
      </div>
    </div>
  </el-drawer>
</template>

<script setup>
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'

import { useAgentSessionStore } from '../../../stores/agentSession.js'

const props = defineProps({
  visible: { type: Boolean, default: false },
})
const emit = defineEmits(['update:visible'])

const sessionStore = useAgentSessionStore()

/** 打开抽屉时拉一次列表 */
function onOpen() {
  reload()
}

async function reload() {
  await sessionStore.loadSessions()
}

function isCurrent(s) {
  return sessionStore.current?.id === s.id
}

function statusText(status) {
  return status === 'running' ? '进行中' : '已停止'
}

function statusType(status) {
  return status === 'running' ? 'success' : 'info'
}

/** 毫秒时间戳 → 本地时间 */
function formatTime(ts) {
  if (!ts) return ''
  const d = new Date(Number(ts))
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

/** 工作空间目录只显示最后两段（前面的盘符 / 路径太长） */
function shortPath(cwd) {
  const parts = String(cwd).split(/[\\/]/).filter(Boolean)
  if (parts.length <= 2) return cwd
  return `…/${parts.slice(-2).join('/')}`
}

/** 点一条 → 恢复该会话 */
async function onRestore(s) {
  try {
    await sessionStore.restoreSession(s)
    ElMessage.success(`已恢复会话：${s.title || '新会话'}`)
  } catch (e) {
    ElMessage.error(e?.message || '恢复会话失败')
  }
}

/** 停止会话 */
async function onStop(s) {
  try {
    await sessionStore.stopSession(s.id)
    ElMessage.success('会话已停止')
  } catch (e) {
    ElMessage.error(e?.message || '停止会话失败')
  }
}

/** 删除会话（连同对话内容） */
async function onDelete(s) {
  try {
    await ElMessageBox.confirm(
      `确定删除会话「${s.title || '新会话'}」吗？它的对话内容也会一起删除。`,
      '删除会话',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return   // 用户取消
  }
  try {
    await sessionStore.deleteSession(s.id)
    ElMessage.success('会话已删除')
  } catch (e) {
    ElMessage.error(e?.message || '删除会话失败')
  }
}
</script>

<style scoped>
.drawer-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.drawer-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text);
}

.history-list {
  min-height: 120px;
}

.history-item {
  padding: 10px 12px;
  margin-bottom: 8px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--bg-surface);
  cursor: pointer;
  transition: border-color var(--transition), background var(--transition);
}

.history-item:hover {
  border-color: var(--color-border-glow);
  background: var(--bg-hover);
}

.history-item.active {
  border-color: var(--color-primary);
}

.item-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.item-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.item-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 6px;
  font-size: 11px;
  color: var(--color-text-3);
}

.item-agent {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.item-time {
  margin-left: auto;
  flex: none;
}

.item-cwd {
  margin-top: 6px;
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--color-text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.item-actions {
  display: flex;
  justify-content: flex-end;
  gap: 4px;
  margin-top: 4px;
}
</style>
