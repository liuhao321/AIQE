<template>
  <div class="page-container func-page">
    <!-- 操作栏：标题 + 数量 + 「!」悬停提示（左） / 按钮组（右），底部细分割线 -->
    <div class="page-action-bar">
      <div class="page-title-area">
        <h1 class="page-title">
          AI-动态函数管理
          <span v-if="currentProject" class="count">共 {{ totalFunctions }} 个函数</span>
          <el-tooltip placement="bottom" effect="dark" popper-class="action-hint-popper">
            <template #content>
              <span v-if="currentProject">
                当前项目 {{ currentProject.name }}，按【类型】分类管理，代码落盘到 <code>AI-动态函数管理/{类型}/{函数代码}.py</code>
              </span>
              <span v-else>请先在左侧选择项目</span>
            </template>
            <el-icon class="hint-icon"><InfoFilled /></el-icon>
          </el-tooltip>
        </h1>
      </div>
      <div class="right-actions">
        <el-button :icon="Refresh" :loading="loading" @click="refreshAll" :disabled="!currentProjectId">刷新</el-button>
        <el-button :icon="MagicStick" :disabled="!currentProjectId" @click="onAiGenerate">AI 生成</el-button>
        <el-button type="primary" :icon="Plus" :disabled="!currentProjectId" @click="openCreateDialog">新增函数</el-button>
      </div>
    </div>

    <div v-if="!currentProjectId" class="empty-tip">
      <el-empty description="请先选择项目，再管理函数" />
    </div>

    <div v-else class="layout">
      <!-- 左侧：类型列表 -->
      <aside class="type-pane">
        <div class="pane-header">
          <span class="pane-title">函数类型</span>
          <el-button size="small" type="primary" plain :icon="Plus" @click="openTypeDialog()">新增</el-button>
        </div>
        <ul class="type-list">
          <li
            v-for="t in typeList"
            :key="t.name"
            class="type-item"
            :class="{ active: selectedType === t.name, 'is-preset': t.isPreset }"
            @click="selectedType = t.name"
          >
            <span class="type-name">
              <el-icon><FolderOpened /></el-icon>
              <span>{{ t.name }}</span>
            </span>
            <span class="type-meta">
              <el-tag size="small" effect="plain" type="info">{{ t.count }}</el-tag>
              <el-dropdown trigger="click" @command="(c) => onTypeCmd(c, t)" @click.stop>
                <el-button text :icon="MoreFilled" size="small" class="more-btn" />
                <template #dropdown>
                  <el-dropdown-item command="rename" :icon="Edit">重命名</el-dropdown-item>
                  <el-dropdown-item command="delete" :icon="Delete" :disabled="t.isPreset" divided>删除</el-dropdown-item>
                </template>
              </el-dropdown>
            </span>
          </li>
          <li v-if="!typeList.length" class="type-empty">暂无类型</li>
        </ul>
      </aside>

      <!-- 右侧：函数表格 -->
      <main class="func-pane" v-loading="loading">
        <div class="pane-toolbar">
          <el-input
            v-model="keyword"
            placeholder="搜索函数代码 / 名称 / 描述"
            clearable
            style="width: 240px"
          >
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
          <el-checkbox v-model="includeDisabled" label="含禁用" />
          <span class="grow" />
          <span class="meta-text">
            {{ filteredFunctions.length }} / {{ functions.length }}
          </span>
        </div>

        <el-table v-if="filteredFunctions.length" :data="filteredFunctions" stripe border height="100%">
          <el-table-column prop="code" label="函数代码" width="320">
            <template #default="{ row }">
              <code class="code-cell">{{ row.code }}</code>
            </template>
          </el-table-column>
          <el-table-column prop="name" label="函数名称" min-width="180" />
          <el-table-column prop="type" label="类型" width="120">
            <template #default="{ row }">
              <el-tag size="small" effect="plain">{{ row.type }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag v-if="row.enabled" type="success" size="small">启用</el-tag>
              <el-tag v-else type="info" size="small">禁用</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="更新时间" width="170">
            <template #default="{ row }">{{ formatTime(row.updatedAt) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="250" fixed="right">
            <template #default="{ row }">
              <div class="row-actions">
                <el-button size="small" :icon="Edit" @click="openEditDialog(row)">编辑</el-button>
                <el-button size="small" :type="row.enabled ? 'warning' : 'success'" :icon="row.enabled ? 'CircleClose' : 'CircleCheck'" @click="onToggle(row)">
                  {{ row.enabled ? '禁用' : '启用' }}
                </el-button>
                <el-button size="small" type="danger" :icon="Delete" @click="onDelete(row)">删除</el-button>
              </div>
            </template>
          </el-table-column>
        </el-table>

        <el-empty v-else description="暂无函数" />
      </main>
    </div>

    <!-- 新增 / 编辑函数弹窗 -->
    <FunctionEditDialog
      v-if="editOpen"
      v-model="editOpen"
      :project-id="currentProjectId"
      :mode="editMode"
      :record="editRecord"
      :type-list="typeList"
      @saved="refreshAll"
    />

    <!-- 新增类型 弹窗 -->
    <el-dialog v-model="typeDialogOpen" title="新增函数类型" width="460px" :close-on-click-modal="false">
      <el-form ref="typeFormRef" :model="typeForm" :rules="typeRules" label-width="90px">
        <el-form-item label="类型名称" prop="name">
          <el-input v-model="typeForm.name" placeholder="例如 加密 / 数据库 / 自定义" />
          <div class="form-hint">仅允许英文/数字/下划线/中文</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="typeDialogOpen = false">取消</el-button>
        <el-button type="primary" :loading="typeSubmitting" @click="onCreateType">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { storeToRefs } from 'pinia'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { funcTypeApi, functionApi } from '../../../api/function.js'
import FunctionEditDialog from '../../../components/dialogs/FunctionEditDialog.vue'
import {
  Plus, Refresh, Search, MoreFilled, MagicStick, InfoFilled,
  FolderOpened, Edit, Delete, CircleClose, CircleCheck,
} from '@element-plus/icons-vue'

const projectStore = useCurrentProjectStore()
const { currentProject } = storeToRefs(projectStore)
const currentProjectId = computed(() => projectStore.currentProjectId || '')

watch(() => projectStore.currentProjectId, (v) => { if (v) refreshAll() })

const typeList = ref([])
const functions = ref([])
const loading = ref(false)
const keyword = ref('')
const includeDisabled = ref(true)
const selectedType = ref('')  // 留空 = 全部

const totalFunctions = computed(() => functions.value.length)

const filteredFunctions = computed(() => {
  let list = functions.value
  if (selectedType.value) {
    list = list.filter(f => f.type === selectedType.value)
  }
  if (!includeDisabled.value) {
    list = list.filter(f => f.enabled)
  }
  if (keyword.value.trim()) {
    const k = keyword.value.trim().toLowerCase()
    list = list.filter(f =>
      f.code.toLowerCase().includes(k) ||
      f.name.toLowerCase().includes(k) ||
      (f.description || '').toLowerCase().includes(k)
    )
  }
  return list
})

async function refreshAll() {
  if (!currentProjectId.value) {
    typeList.value = []
    functions.value = []
    return
  }
  loading.value = true
  try {
    const [tRes, fRes] = await Promise.all([
      funcTypeApi.list(currentProjectId.value),
      functionApi.list(currentProjectId.value, { includeDisabled: includeDisabled.value }),
    ])
    typeList.value = tRes.ok ? (tRes.data || []) : []
    functions.value = fRes.ok ? (fRes.data || []) : []
    if (!tRes.ok) ElMessage.error(tRes.message || '加载类型失败')
    if (!fRes.ok) ElMessage.error(fRes.message || '加载函数失败')
  } finally {
    loading.value = false
  }
}

async function refreshFunctions() {
  if (!currentProjectId.value) {
    functions.value = []
    return
  }
  const r = await functionApi.list(currentProjectId.value, { includeDisabled: true })
  functions.value = r.ok ? (r.data || []) : []
}

async function refreshTypes() {
  if (!currentProjectId.value) return
  const r = await funcTypeApi.list(currentProjectId.value)
  typeList.value = r.ok ? (r.data || []) : []
}

// ---------- 函数 增删改 ----------
const editOpen = ref(false)
const editMode = ref('create')  // 'create' | 'edit'
const editRecord = ref(null)

function openCreateDialog() {
  if (!currentProjectId.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  editMode.value = 'create'
  editRecord.value = null
  editOpen.value = true
}

function openEditDialog(row) {
  editMode.value = 'edit'
  editRecord.value = row
  editOpen.value = true
}

async function onDelete(row) {
  try {
    await ElMessageBox.confirm(
      `确认删除函数「${row.name}」（${row.type}/${row.code}）？\n磁盘上的 .py 和 .meta.yaml 都会被移除。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
    )
  } catch { return }
  const r = await functionApi.remove(currentProjectId.value, row.code, row.type)
  if (r.ok) {
    ElMessage.success('删除成功')
    refreshAll()
  } else {
    ElMessage.error(r.message || '删除失败')
  }
}

async function onToggle(row) {
  const r = await functionApi.toggle(currentProjectId.value, row.code, row.type)
  if (r.ok) {
    ElMessage.success(row.enabled ? '已禁用' : '已启用')
    refreshAll()
  } else {
    ElMessage.error(r.message || '操作失败')
  }
}

function onAiGenerate() {
  ElMessage.info('AI 生成函数：占位（后续接入真实生成能力）')
}

// ---------- 类型 增删改 ----------
const typeDialogOpen = ref(false)
const typeSubmitting = ref(false)
const typeFormRef = ref()
const typeForm = reactive({ name: '' })
const typeRules = {
  name: [
    { required: true, message: '请输入类型名称', trigger: 'blur' },
    { pattern: /^[A-Za-z0-9_一-龥]+$/, message: '仅允许英文/数字/下划线/中文', trigger: 'blur' },
  ],
}

function openTypeDialog() {
  if (!currentProjectId.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  typeForm.name = ''
  typeDialogOpen.value = true
}

async function onCreateType() {
  await typeFormRef.value.validate()
  typeSubmitting.value = true
  try {
    const r = await funcTypeApi.create(currentProjectId.value, { name: typeForm.name.trim() })
    if (r.ok) {
      ElMessage.success('类型创建成功')
      typeDialogOpen.value = false
      await refreshTypes()
      selectedType.value = typeForm.name.trim()
    } else {
      ElMessage.error(r.message || '创建失败')
    }
  } finally {
    typeSubmitting.value = false
  }
}

async function onTypeCmd(cmd, t) {
  if (cmd === 'rename') {
    try {
      const { value } = await ElMessageBox.prompt(
        `重命名类型「${t.name}」`,
        '重命名',
        { inputValue: t.name, inputValidator: (v) => /^[A-Za-z0-9_一-龥]+$/.test((v || '').trim()) || '仅允许英文/数字/下划线/中文' }
      )
      const newName = (value || '').trim()
      if (!newName || newName === t.name) return
      const r = await funcTypeApi.rename(currentProjectId.value, t.name, { name: newName })
      if (r.ok) {
        ElMessage.success('重命名成功')
        await refreshTypes()
        if (selectedType.value === t.name) selectedType.value = newName
        refreshFunctions()
      } else {
        ElMessage.error(r.message || '重命名失败')
      }
    } catch { /* canceled */ }
  } else if (cmd === 'delete') {
    try {
      await ElMessageBox.confirm(
        `确认删除类型「${t.name}」？该类型下的所有函数也会被移除。`,
        '删除确认',
        { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
      )
    } catch { return }
    const r = await funcTypeApi.remove(currentProjectId.value, t.name)
    if (r.ok) {
      ElMessage.success('类型已删除')
      if (selectedType.value === t.name) selectedType.value = ''
      await refreshAll()
    } else {
      ElMessage.error(r.message || '删除失败')
    }
  }
}

function formatTime(ms) {
  if (!ms) return '-'
  const d = new Date(ms)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

onMounted(refreshAll)
</script>

<style scoped>
/* 页面根：占满布局分配的高度，让 .layout 内部自行滚动（进入页面无整页滚动条） */
.func-page {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

/* 操作列：与 MCP 中心一致（左对齐小号按钮组） */
.row-actions {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
}

/* 操作栏：标题 + 提示（左） / 按钮组（右），细分割线（与项目中心同款） */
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

.empty-tip { margin-top: 40px; }

.layout {
  display: flex;
  gap: 12px;
  /* 高度由布局层分配（页面根 flex column），不再用 100vh 魔法数 */
  flex: 1;
  min-height: 0;
}

/* 左侧类型面板 */
.type-pane {
  width: 240px;
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.pane-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 12px 14px;
  border-bottom: 1px solid var(--color-border);
}
.pane-title {
  font-size: 14px; font-weight: 600; color: var(--color-text);
}
.type-list {
  list-style: none; margin: 0; padding: 6px;
  flex: 1; overflow-y: auto;
}
.type-item {
  display: flex; align-items: center; justify-content: space-between;
  padding: 8px 10px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 13px;
  color: var(--color-text-2);
  transition: background 0.15s;
}
.type-item:hover { background: var(--el-fill-color-light); }
.type-item.active {
  background: rgba(0, 212, 255, 0.12);
  color: var(--color-text);
  font-weight: 600;
}
.type-item.is-preset .type-name::after {
  content: '·预置';
  font-size: 11px;
  margin-left: 6px;
  color: var(--color-text-3);
  font-weight: 400;
}
.type-name {
  display: flex; align-items: center; gap: 6px;
  flex: 1; min-width: 0;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.type-meta {
  display: flex; align-items: center; gap: 4px;
}
.more-btn { padding: 2px; }
.type-empty {
  text-align: center;
  color: var(--color-text-3);
  font-size: 12px;
  padding: 24px 0;
}

/* 右侧函数面板 */
.func-pane {
  flex: 1;
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.pane-toolbar {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--color-border);
}
.pane-toolbar .grow { flex: 1; }
.code-cell {
  font-family: 'JetBrains Mono', Consolas, monospace;
  color: var(--color-primary);
  background: var(--color-primary-soft);
  padding: 1px 6px;
  border-radius: 3px;
  font-size: 12px;
}
.form-hint { font-size: 12px; color: var(--color-text-3); margin-top: 2px; line-height: 1.5; }
/* 页头说明已并入 page-action-bar 的 action-hint（含行内 code 样式） */
</style>
