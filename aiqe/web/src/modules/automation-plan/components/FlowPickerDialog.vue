<template>
  <el-dialog
    :model-value="visible"
    @update:model-value="(v) => emit('update:visible', v)"
    title="选择编排文件"
    width="960px"
    :close-on-click-modal="false"
    top="5vh"
    @closed="onClosed"
  >
    <div class="picker-layout" v-loading="loading">
      <!-- 左：分组（按优先级） -->
      <aside class="picker-side">
        <div class="side-header">
          <el-icon><Files /></el-icon>
          <span>按优先级分组</span>
        </div>
        <ul class="type-tree">
          <li
            class="type-item"
            :class="{ active: selectedGroup === '' }"
            @click="onGroupClick('')"
          >
            <el-icon><Files /></el-icon>
            <span>全部</span>
            <el-tag size="small" effect="plain" type="info" class="ml-auto">{{ allFlows.length }}</el-tag>
          </li>
          <li
            v-for="g in priorityGroups"
            :key="g.key"
            class="type-item"
            :class="{ active: selectedGroup === g.key }"
            @click="onGroupClick(g.key)"
          >
            <el-icon><FolderOpened /></el-icon>
            <span>{{ g.label }}</span>
            <el-tag size="small" effect="plain" type="info" class="ml-auto">{{ g.count }}</el-tag>
          </li>
          <li v-if="!allFlows.length" class="type-empty">暂无可用编排</li>
        </ul>
      </aside>

      <!-- 右：列表 -->
      <main class="picker-main">
        <div class="main-header">
          <el-input
            v-model="keyword"
            placeholder="搜索编排名称 / 说明 / ID"
            clearable
            @input="onSearchInput"
            class="search-input"
          >
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
          <span class="grow" />
          <span class="count-tip">
            已选 <b>{{ selectedSnapshot.length }}</b>
            <template v-if="selectedGroup">·「{{ groupLabel(selectedGroup) }}」</template>
          </span>
        </div>

        <el-table
          ref="tableRef"
          :data="pagedFlows"
          stripe
          border
          height="100%"
          :row-key="(row) => row.id"
          @selection-change="onSelectionChange"
        >
          <el-table-column type="selection" width="48" :selectable="() => true" />
          <el-table-column prop="name" label="编排名称" min-width="220">
            <template #default="{ row }">
              <div class="name-cell">
                <el-icon class="name-icon"><Connection /></el-icon>
                <span class="name-text">{{ row.name || '(未命名)' }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="description" label="说明" min-width="240">
            <template #default="{ row }">
              <span class="desc-text">{{ row.description || '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="优先级" width="90" align="center">
            <template #default="{ row }">
              <el-tag size="small" :type="priorityType(row.priority)" effect="plain">
                {{ priorityLabel(row.priority) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="节点数" width="80" align="center">
            <template #default="{ row }">
              <el-tag size="small" :type="row.nodeCount ? 'success' : 'info'" effect="plain">
                {{ row.nodeCount }}
              </el-tag>
            </template>
          </el-table-column>
        </el-table>

        <div class="pager-bar">
          <el-pagination
            layout="prev, pager, next, total, jumper"
            :total="filteredFlows.length"
            :page-size="pageSize"
            :current-page="page"
            @current-change="(p) => (page = p)"
            small
          />
        </div>
      </main>
    </div>

    <template #footer>
      <el-button @click="emit('update:visible', false)">取消</el-button>
      <el-button type="primary" :disabled="!selectedSnapshot.length" @click="onConfirm">
        确定（{{ selectedSnapshot.length }}）
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  Files, FolderOpened, Search, Connection,
} from '@element-plus/icons-vue'
import { automationFlowApi } from '../../../api/automation-flow.js'

const props = defineProps({
  visible: { type: Boolean, default: false },
  projectId: { type: String, default: '' },
  /** 已选中的编排快照 [{id, name, nodeCount}]，用作打开弹窗时的回显 */
  selected: { type: Array, default: () => [] },
})
const emit = defineEmits(['update:visible', 'confirm'])

// ============================================================
// 状态
// ============================================================
const loading = ref(false)
const allFlows = ref([])
const selectedGroup = ref('')        // '' = 全部；或 'high' | 'medium' | 'low'
const keyword = ref('')
const page = ref(1)
const pageSize = ref(10)
const tableRef = ref(null)

const selectedSnapshot = ref([])      // [{id, name, nodeCount, priority?}]

// ============================================================
// 工具
// ============================================================
function priorityLabel(p) {
  if (p === 'high') return '高'
  if (p === 'low') return '低'
  return '中'
}
function priorityType(p) {
  if (p === 'high') return 'danger'
  if (p === 'low') return 'info'
  return 'warning'
}
function groupLabel(g) {
  if (g === 'high') return '高优先级'
  if (g === 'low') return '低优先级'
  if (g === 'medium') return '中优先级'
  return g
}

// ============================================================
// 数据加载
// ============================================================
async function loadFlows() {
  if (!props.projectId) {
    allFlows.value = []
    return
  }
  loading.value = true
  try {
    const r = await automationFlowApi.list(props.projectId)
    if (!r.ok) {
      ElMessage.error(r.message || '加载编排失败')
      allFlows.value = []
      return
    }
    allFlows.value = Array.isArray(r.data) ? r.data : []
  } catch (e) {
    ElMessage.error(e?.message || '加载编排失败')
    allFlows.value = []
  } finally {
    loading.value = false
  }
}

// ============================================================
// 分组 + 过滤 + 分页
// ============================================================
const priorityGroups = computed(() => {
  const counts = { high: 0, medium: 0, low: 0 }
  for (const f of allFlows.value) {
    const k = (f.priority || 'medium')
    if (counts[k] !== undefined) counts[k] += 1
  }
  return [
    { key: 'high', label: '高优先级', count: counts.high },
    { key: 'medium', label: '中优先级', count: counts.medium },
    { key: 'low', label: '低优先级', count: counts.low },
  ]
})

const filteredFlows = computed(() => {
  let list = allFlows.value
  if (selectedGroup.value) {
    list = list.filter((f) => (f.priority || 'medium') === selectedGroup.value)
  }
  const k = (keyword.value || '').trim().toLowerCase()
  if (k) {
    list = list.filter((f) =>
      (f.name || '').toLowerCase().includes(k) ||
      (f.description || '').toLowerCase().includes(k) ||
      (f.id || '').toLowerCase().includes(k)
    )
  }
  return list
})

const pagedFlows = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return filteredFlows.value.slice(start, start + pageSize.value)
})

// ============================================================
// 交互
// ============================================================
function onGroupClick(g) {
  selectedGroup.value = g
  page.value = 1
}
function onSearchInput() {
  page.value = 1
}
function onSelectionChange(rows) {
  selectedSnapshot.value = (rows || []).map((r) => ({
    sourceFlowId: r.id,
    sourceFlowFile: `${r.id}.yaml`,
    name: r.name || '',
    nodeCount: Number(r.nodeCount) || 0,   // 仅前端快照；后端不强要求存
    priority: r.priority || 'medium',
    tags: Array.isArray(r.tags) ? [...r.tags] : [],
  }))
}

function onConfirm() {
  // 按"源列表"顺序排序（allFlows 是按 mtime 倒序）——保证回显顺序稳定
  const orderMap = new Map(allFlows.value.map((f, i) => [f.id, i]))
  const sorted = [...selectedSnapshot.value].sort(
    (a, b) => (orderMap.get(a.id) ?? 9999) - (orderMap.get(b.id) ?? 9999)
  )
  emit('confirm', sorted)
  emit('update:visible', false)
}

function onClosed() {
  // 关闭后清空搜索 + 分页，但保留 allFlows（避免每次打开都重新拉）
  selectedGroup.value = ''
  keyword.value = ''
  page.value = 1
  selectedSnapshot.value = []
}

// 打开弹窗时：拉数据 + 按已选回填勾选状态
watch(
  () => props.visible,
  async (v) => {
    if (!v) return
    await loadFlows()
    // 等表格渲染再回填勾选
    setTimeout(() => {
      if (!tableRef.value || !props.selected.length) return
      for (const s of props.selected) {
        const sfid = s.sourceFlowId || s.id
        if (!sfid) continue
        const row = allFlows.value.find((f) => f.id === sfid)
        if (row) tableRef.value.toggleRowSelection(row, true)
      }
    }, 50)
  }
)
</script>

<style scoped>
.picker-layout {
  display: flex;
  height: 60vh;
  gap: 0;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  overflow: hidden;
}

.picker-side {
  width: 220px;
  flex-shrink: 0;
  background: rgba(15, 23, 42, 0.4);
  border-right: 1px solid var(--color-border);
  display: flex;
  flex-direction: column;
}
html[data-theme="light"] .picker-side { background: rgba(248, 250, 252, 0.8); }

.picker-side .side-header {
  padding: 12px 14px;
  font-weight: 600;
  font-size: 13px;
  display: flex; align-items: center; gap: 6px;
  border-bottom: 1px solid var(--color-border);
  color: var(--color-text);
}

.picker-side .type-tree {
  list-style: none; margin: 0; padding: 6px;
  flex: 1; overflow: auto;
}

.picker-side .type-item {
  display: flex; align-items: center; gap: 6px;
  padding: 7px 10px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  font-size: 13px;
  color: var(--color-text-2);
  transition: var(--transition, 200ms);
  user-select: none;
}
.picker-side .type-item:hover {
  background: rgba(0, 212, 255, 0.08);
  color: var(--color-text);
}
.picker-side .type-item.active {
  background: rgba(0, 212, 255, 0.18);
  color: var(--color-primary);
  font-weight: 600;
}
.picker-side .ml-auto { margin-left: auto; }
.picker-side .type-empty {
  padding: 14px; font-size: 12px;
  color: var(--color-text-3); text-align: center;
}

.picker-main {
  flex: 1; min-width: 0;
  display: flex; flex-direction: column;
  padding: 12px;
  gap: 10px;
}
.picker-main .main-header {
  display: flex; align-items: center; gap: 12px;
}
.picker-main .search-input { width: 260px; }
.picker-main .grow { flex: 1; }
.picker-main .count-tip {
  font-size: 12px; color: var(--color-text-3);
}
.picker-main .pager-bar {
  display: flex; justify-content: flex-end;
  padding: 6px 0 0;
}

.name-cell { display: flex; align-items: center; gap: 8px; }
.name-icon { color: var(--color-primary); }
.name-text { font-weight: 500; color: var(--color-text); }
.desc-text {
  color: var(--color-text-2);
  font-size: 13px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  display: inline-block; max-width: 360px;
}

:deep(.el-dialog__body) { padding-top: 16px; padding-bottom: 12px; }
</style>