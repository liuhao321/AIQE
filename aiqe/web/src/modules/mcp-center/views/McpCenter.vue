<template>
  <div class="page-container">
    <!-- 操作栏：标题 + 数量 + 「!」悬停提示（左） / 按钮组（右），底部细分割线 -->
    <div class="page-action-bar">
      <div class="page-title-area">
        <h1 class="page-title">
          MCP 中心
          <span v-if="projectId" class="count">共 {{ stats.total }} 个 MCP</span>
          <el-tooltip placement="bottom" effect="dark" popper-class="action-hint-popper">
            <template #content>
              <span v-if="projectId">
                当前项目 {{ projectStore.currentProject?.name }}，管理工作空间
                <code>.aiqe/mcp</code> 下的 MCP 服务配置（每个 MCP 是一个 JSON 配置文件），
                文件落盘到 <code>{{ mcpDirLabel }}</code>
                <template v-if="distText"><br />类型分布：{{ distText }}</template>
              </span>
              <span v-else>请先到「项目列表」选择一个当前项目</span>
            </template>
            <el-icon class="hint-icon"><InfoFilled /></el-icon>
          </el-tooltip>
        </h1>
      </div>
      <div class="right-actions">
        <el-button :icon="Refresh" :loading="loading" @click="load" :disabled="!projectId">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate" :disabled="!projectId">新增 MCP</el-button>
      </div>
    </div>

    <!-- 未选项目：引导 -->
    <div v-if="!projectId" class="glass-card">
      <el-empty description="请先到「项目列表」选择一个当前项目">
        <el-button type="primary" @click="goProjectCenter">前往项目列表</el-button>
      </el-empty>
    </div>

    <div v-else class="glass-card mcp-card">
      <el-table :data="rows" v-loading="loading" class="mcp-table">
          <el-table-column prop="name" label="MCP 名称" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">
              <span class="cell-strong mono">{{ row.name }}</span>
            </template>
          </el-table-column>
          <el-table-column label="类型" width="130">
            <template #default="{ row }">
              <el-tag class="type-tag" :class="`type-${typeKey(row.type)}`">
                <el-icon><component :is="typeIcon(row.type)" /></el-icon>
                {{ typeLabel(row.type) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="description" label="说明" min-width="220" show-overflow-tooltip>
            <template #default="{ row }">
              <span :class="row.description ? '' : 'text-3'">{{ row.description || '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="更新时间" width="190">
            <template #default="{ row }">
              <span class="text-3 mono time-cell">{{ formatTime(row.updatedAt) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="250">
            <template #default="{ row }">
              <div class="row-actions">
                <el-button size="small" :icon="View" @click="openView(row)">查看</el-button>
                <el-button size="small" :icon="EditPen" @click="openEdit(row)">编辑</el-button>
                <el-button size="small" type="danger" :icon="Delete" @click="onDelete(row)">删除</el-button>
              </div>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="当前项目还没有 MCP，点击右上角「新增 MCP」创建" />
          </template>
      </el-table>
    </div>

    <!-- 新增 / 编辑 / 查看 MCP（共用一个弹窗） -->
    <McpFormDialog
      v-model="dialogVisible"
      :mode="dialogMode"
      :project-id="projectId"
      :mcp="activeRow"
      @saved="onDialogSaved"
      @edit-request="dialogMode = 'edit'"
    />
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onActivated } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Plus, View, EditPen, Delete, Cpu, Link, QuestionFilled, InfoFilled } from '@element-plus/icons-vue'
import { mcpApi } from '../../../api/mcp.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import McpFormDialog from '../components/McpFormDialog.vue'

const router = useRouter()
const projectStore = useCurrentProjectStore()

const projectId = computed(() => projectStore.currentProjectId || '')
const mcpDirLabel = computed(() => {
  const p = projectStore.currentProject?.workspacePath
  return p ? `${p}\\.aiqe\\mcp` : '.aiqe\\mcp'
})

const rows = ref([])
const stats = ref({ total: 0, command: 0, http: 0, unknown: 0 })
const loading = ref(false)

/** 类型分布小字：命令 N · HTTP N（未知类型存在时才追加） */
const distText = computed(() => {
  if (!stats.value.total) return ''
  const parts = [`命令 ${stats.value.command || 0}`, `HTTP ${stats.value.http || 0}`]
  if (stats.value.unknown) parts.push(`未知 ${stats.value.unknown}`)
  return parts.join(' · ')
})

// 弹窗：新增 / 编辑 / 查看 共用一个组件
const dialogVisible = ref(false)
// 弹窗模式：create = 新增 / edit = 编辑 / view = 查看（只读）
const dialogMode = ref('create')
// 正在编辑 / 查看的 MCP（列表行对象）
const activeRow = ref(null)

// ---------- 列表 ----------

async function load() {
  if (!projectId.value) {
    rows.value = []
    return
  }
  loading.value = true
  try {
    const data = await mcpApi.list(projectId.value)
    rows.value = Array.isArray(data) ? data : []
  } catch (e) {
    rows.value = []
    ElMessage.error(e.message || '加载 MCP 列表失败')
  } finally {
    loading.value = false
  }
}

/** 统计（顶部数量徽章：实时反映增删后的数量） */
async function loadStats() {
  if (!projectId.value) {
    stats.value = { total: 0, command: 0, http: 0, unknown: 0 }
    return
  }
  try {
    const data = await mcpApi.stats(projectId.value)
    stats.value = { total: 0, command: 0, http: 0, unknown: 0, ...(data || {}) }
  } catch {
    stats.value = { total: 0, command: 0, http: 0, unknown: 0 }
  }
}

// ---------- 弹窗（新增 / 编辑 / 查看） ----------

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

/** 查看：弹窗只读展示 */
function openView(row) {
  activeRow.value = row
  dialogMode.value = 'view'
  dialogVisible.value = true
}

/** 弹窗里新增 / 保存成功 → 刷新列表 + 统计 */
async function onDialogSaved() {
  await load()
  await loadStats()
}

// ---------- 删除 ----------

async function onDelete(row) {
  try {
    await ElMessageBox.confirm(
      `确定要删除 MCP「${row.name}」吗？配置文件 ${row.fileName} 会被永久删除。`,
      '删除 MCP',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch { return }   // 用户取消
  const r = await mcpApi.remove(projectId.value, row.name)
  if (!r.ok) {
    ElMessage.error(r.message || '删除失败')
    return
  }
  ElMessage.success('已删除')
  await load()
  await loadStats()
}

// ---------- 工具 ----------

function typeLabel(value) {
  if (value === 'command') return '命令'
  if (value === 'http') return 'HTTP'
  return '未知'
}

function typeKey(value) {
  if (value === 'command') return 'command'
  if (value === 'http') return 'http'
  return 'unknown'
}

function typeIcon(value) {
  return { command: Cpu, http: Link, unknown: QuestionFilled }[typeKey(value)]
}

function formatTime(ts) {
  if (!ts) return '-'
  const d = new Date(ts)
  const p = (n) => (n < 10 ? '0' + n : '' + n)
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

function goProjectCenter() {
  router.push({ name: 'ProjectCenterList' }).catch(() => {})
}

// 切项目 → 重新加载该项目的 MCP
watch(projectId, (id) => {
  if (id) {
    load()
    loadStats()
  } else {
    rows.value = []
    stats.value = { total: 0, command: 0, http: 0, unknown: 0 }
  }
})

onMounted(() => {
  load()
  loadStats()
})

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
  loadStats()
})
</script>

<style scoped>
/* ===== 操作栏（与环境页一致） ===== */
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

/* ===== 列表卡 ===== */
.mcp-card { padding: 0; }

/* ===== 表格 ===== */
.cell-strong { font-weight: 600; color: var(--color-text); }
/* 时间不换行（列宽固定，别折成两行） */
.time-cell { white-space: nowrap; font-size: 12.5px; }

/* 操作列：与 Skill 中心卡片里的操作按钮保持一致（小号实心按钮）；
   左对齐（表头与内容一致），列宽 250 保证三个按钮放得下不裁切 */
.row-actions {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
}

/* 表头：细一点、正常字距（贴合参考稿的克制排版） */
.mcp-table :deep(th.el-table__cell) {
  font-size: 13px !important;
  font-weight: 500 !important;
  text-transform: none !important;
  letter-spacing: 0 !important;
  color: var(--color-text-3) !important;
}
.mcp-table :deep(td.el-table__cell) {
  padding-top: 13px;
  padding-bottom: 13px;
}

/* ===== 类型徽章 ===== */
.type-tag {
  height: 24px;
  padding: 0 10px;
  border-radius: 6px;
  font-family: inherit;
  font-size: 12px;
  font-weight: 500;
  letter-spacing: 0;
  gap: 4px;
}
.type-tag .el-icon { font-size: 13px; }
.type-command {
  --el-tag-text-color: #7dd3fc;
  --el-tag-bg-color: rgba(14, 165, 233, 0.14);
  --el-tag-border-color: rgba(56, 189, 248, 0.35);
}
.type-http {
  --el-tag-text-color: #6ee7b7;
  --el-tag-bg-color: rgba(16, 185, 129, 0.12);
  --el-tag-border-color: rgba(52, 211, 153, 0.32);
}
.type-unknown {
  --el-tag-text-color: var(--color-text-3);
  --el-tag-bg-color: rgba(148, 163, 184, 0.10);
  --el-tag-border-color: var(--color-border);
}

/* ===== 浅色主题 ===== */
html[data-theme="light"] .type-command {
  --el-tag-text-color: #0284c7;
  --el-tag-bg-color: #e0f2fe;
  --el-tag-border-color: #bae6fd;
}
html[data-theme="light"] .type-http {
  --el-tag-text-color: #16a34a;
  --el-tag-bg-color: #dcfce7;
  --el-tag-border-color: #bbf7d0;
}
html[data-theme="light"] .type-unknown {
  --el-tag-text-color: #1a2233;
  --el-tag-bg-color: rgba(15, 30, 60, 0.05);
  --el-tag-border-color: rgba(15, 30, 60, 0.10);
}
</style>
