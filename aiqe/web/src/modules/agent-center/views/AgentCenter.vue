<template>
  <div class="page-container">
    <!-- 操作栏：标题 + 数量 + 「!」悬停提示（左） / 按钮组（右），底部细分割线 -->
    <div class="page-action-bar">
      <div class="page-title-area">
        <h1 class="page-title">
          智能体中心
          <span v-if="projectId" class="count">共 {{ rows.length }} 个智能体</span>
          <el-tooltip placement="bottom" effect="dark" popper-class="action-hint-popper">
            <template #content>
              <span v-if="projectId">
                当前项目 {{ projectStore.currentProject?.name }}，每个智能体一条数据库记录，
                文件落盘到 <code>{{ agentsDirLabel }}</code>
              </span>
              <span v-else>请先到「项目列表」选择一个当前项目</span>
            </template>
            <el-icon class="hint-icon"><InfoFilled /></el-icon>
          </el-tooltip>
        </h1>
      </div>
      <div class="right-actions">
        <el-button :icon="Refresh" :loading="loading" @click="load" :disabled="!projectId">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate" :disabled="!projectId">新增智能体</el-button>
      </div>
    </div>

    <!-- 未选项目：引导 -->
    <div v-if="!projectId" class="glass-card">
      <el-empty description="请先到「项目列表」选择一个当前项目">
        <el-button type="primary" @click="goProjectCenter">前往项目列表</el-button>
      </el-empty>
    </div>

      <!-- 列表 -->
      <div v-loading="loading" class="agent-body">
        <el-empty
          v-if="!loading && !rows.length"
          description="当前项目还没有智能体，点击右上角「新增智能体」创建"
        />
        <div v-else class="agent-grid">
          <article v-for="row in rows" :key="row.id" class="agent-card">
            <div class="card-head">
              <div class="card-icon">
                <el-icon><Avatar /></el-icon>
              </div>
              <h3 class="card-title" :title="row.name">{{ row.name }}</h3>
              <el-tag v-if="!row.enabled" size="small" type="info" effect="plain">已停用</el-tag>
            </div>

            <p class="card-desc">{{ row.description || '（无说明）' }}</p>

            <div class="card-footer">
              <div class="meta-info">
                <div class="meta-row">
                  <el-icon class="meta-icon"><Cpu /></el-icon>
                  <span>模型：{{ row.modelName || '未绑定' }}</span>
                </div>
                <div class="meta-row">
                  <el-icon class="meta-icon"><Files /></el-icon>
                  <span>Skill <b>{{ row.skills?.length || 0 }}</b> 个 · MCP <b>{{ row.mcp?.length || 0 }}</b> 个</span>
                </div>
                <div class="meta-row">
                  <el-icon class="meta-icon"><Clock /></el-icon>
                  <span>{{ formatTime(row.updatedAt) }}</span>
                </div>
                <div class="meta-row">
                  <el-icon class="meta-icon"><FolderOpened /></el-icon>
                  <span class="ws-path" :title="row.workspacePath">{{ row.workspacePath || '—' }}</span>
                </div>
              </div>
              <div class="actions">
                <button class="action-btn" title="编辑" aria-label="编辑" @click="openEdit(row)">
                  <el-icon><EditPen /></el-icon>
                </button>
                <button class="action-btn danger" title="删除" aria-label="删除" @click="onDelete(row)">
                  <el-icon><Delete /></el-icon>
                </button>
              </div>
            </div>
          </article>
        </div>
      </div>

    <!-- 新增 / 编辑智能体（共用一个弹窗） -->
    <AgentFormDialog
      v-model="dialogVisible"
      :mode="dialogMode"
      :project-id="projectId"
      :agent="activeRow"
      @saved="load"
    />
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onActivated } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Plus, EditPen, Delete, Avatar, Cpu, Files, Clock, FolderOpened, InfoFilled } from '@element-plus/icons-vue'
import { agentApi } from '../../../api/agent.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import AgentFormDialog from '../components/AgentFormDialog.vue'

const router = useRouter()
const projectStore = useCurrentProjectStore()

const projectId = computed(() => projectStore.currentProjectId || '')
const agentsDirLabel = computed(() => {
  const p = projectStore.currentProject?.workspacePath
  return p ? `${p}\\.aiqe\\agents` : '.aiqe\\agents'
})

const rows = ref([])
const loading = ref(false)

// 弹窗：新增 / 编辑 共用
const dialogVisible = ref(false)
// 弹窗模式：create = 新增 / edit = 编辑
const dialogMode = ref('create')
// 正在编辑的智能体（列表行对象）
const activeRow = ref(null)

// ---------- 列表 ----------

async function load() {
  if (!projectId.value) {
    rows.value = []
    return
  }
  loading.value = true
  try {
    const data = await agentApi.list(projectId.value)
    rows.value = Array.isArray(data) ? data : []
  } catch (e) {
    rows.value = []
    ElMessage.error(e.message || '加载智能体列表失败')
  } finally {
    loading.value = false
  }
}

// ---------- 弹窗（新增 / 编辑） ----------

/** 新增：字段全空的弹窗 */
function openCreate() {
  activeRow.value = null
  dialogMode.value = 'create'
  dialogVisible.value = true
}

/** 编辑：弹窗回显原值 */
function openEdit(row) {
  activeRow.value = row
  dialogMode.value = 'edit'
  dialogVisible.value = true
}

// ---------- 删除 ----------

async function onDelete(row) {
  try {
    await ElMessageBox.confirm(
      `确定要删除智能体「${row.name}」吗？数据库记录和它的工作空间目录 ${row.workspacePath} 都会被删除。`,
      '删除智能体',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch { return }   // 用户取消
  const r = await agentApi.remove(projectId.value, row.id)
  if (!r.ok) {
    ElMessage.error(r.message || '删除失败')
    return
  }
  ElMessage.success('已删除')
  await load()
}

// ---------- 工具 ----------

function formatTime(ts) {
  if (!ts) return '-'
  const d = new Date(ts)
  const p = (n) => (n < 10 ? '0' + n : '' + n)
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

function goProjectCenter() {
  router.push({ name: 'ProjectCenterList' }).catch(() => {})
}

// 切项目 → 重新加载该项目的智能体
watch(projectId, (id) => {
  if (id) load()
  else rows.value = []
})

onMounted(load)

// 切走再切回时列表被 keep-alive 缓存住了 → 重新拉一次，
// 保证「更新时间 / 数量徽章」都是最新的
let firstActivated = true
onActivated(() => {
  if (firstActivated) {
    // 首次挂载时 onMounted 已经拉过了，别重复请求
    firstActivated = false
    return
  }
  load()
})
</script>

<style scoped>
/* ================= 操作栏（与环境页一致） ================= */
.page-action-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px 16px;
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border);
}
.page-title-area {
  display: flex;
  align-items: baseline;
  gap: 16px;
  min-width: 0;
  flex-wrap: wrap;
}
.page-title {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: var(--color-text);
  display: flex;
  align-items: baseline;
  gap: 10px;
}
.page-title .count {
  font-size: 13px;
  font-weight: 400;
  color: var(--color-text-3);
}
/* 标题旁的「!」提示图标：悬停显示 tooltip */
.page-title .hint-icon {
  font-size: 16px;
  color: var(--color-text-3);
  cursor: help;
  transition: var(--transition);
}
.page-title .hint-icon:hover { color: var(--color-primary); }
.right-actions { display: flex; gap: 8px; margin-left: auto; }

/* ================= 卡片网格（与 Skill 中心一致） ================= */
.agent-body { min-height: 160px; }

.agent-grid {
  display: grid;
  /* 最小 320px，剩余空间平分 */
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 20px;
  padding-bottom: 40px;
}

.agent-card {
  display: flex;
  flex-direction: column;
  padding: 20px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--bg-surface);
  box-shadow: var(--shadow-sm);
  transition: var(--transition);
  height: 100%;          /* 同一行卡片等高 */
}
.agent-card:hover {
  border-color: var(--color-border-glow);
  box-shadow: var(--shadow);
  transform: translateY(-2px);
}

/* 卡片头：图标 + 标题 + 状态 tag */
.card-head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 12px;
}
.card-icon {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius);
  background: var(--bg-surface-2);
  border: 1px solid var(--color-border);
  color: var(--color-text-2);
  font-size: 16px;
}
.card-title {
  margin: 0;
  flex: 1;
  min-width: 0;
  font-size: 15px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--color-text);
  word-break: break-all;
  /* 标题最多两行 */
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* 卡片描述：最多两行，超出省略 */
.card-desc {
  margin: 0 0 16px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--color-text-2);
  flex-grow: 1;          /* 占满剩余空间，把底部推下去 */
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* 卡片底部：元信息 + 操作 */
.card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 16px;
  border-top: 1px dashed var(--color-border);
}
.meta-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--color-text-3);
  min-width: 0;
}
.meta-row {
  display: flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
  overflow: hidden;
}
.meta-row > span {
  overflow: hidden; text-overflow: ellipsis;
}
.meta-icon { font-size: 12px; flex-shrink: 0; }
.meta-row b {
  color: var(--color-primary);
  font-weight: 700;
  margin: 0 2px;
}
/* 工作空间路径：等宽字体 */
.ws-path { font-family: var(--font-mono); }

/* 极简图标操作按钮 */
.actions {
  display: flex;
  gap: 4px;
  flex-shrink: 0;
}
.action-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  padding: 0;
  border-radius: 6px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--color-text-3);
  cursor: pointer;
  font-size: 16px;
  transition: var(--transition);
}
.action-btn:hover {
  background: var(--bg-surface-2);
  border-color: var(--color-border);
  color: var(--color-text);
}
.action-btn.danger:hover {
  background: rgba(244, 63, 94, 0.12);
  border-color: rgba(244, 63, 94, 0.35);
  color: var(--color-danger);
}
</style>
