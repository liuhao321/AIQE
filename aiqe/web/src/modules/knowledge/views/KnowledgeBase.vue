<template>
  <div class="page-container kb-page">
    <!-- 操作栏：标题 + 数量 + 「!」悬停提示（左） / 按钮组（右），底部细分割线 -->
    <div class="page-action-bar">
      <div class="page-title-area">
        <h1 class="page-title">
          知识库
          <span v-if="currentProject" class="count">共 {{ totalFiles }} 个文档</span>
          <el-tooltip placement="bottom" effect="dark" popper-class="action-hint-popper">
            <template #content>
              <span v-if="currentProject">
                当前项目 {{ currentProject.name }}，文档落盘到 <code>AI-知识库/</code>
              </span>
              <span v-else>请先在顶栏选择项目</span>
            </template>
            <el-icon class="hint-icon"><InfoFilled /></el-icon>
          </el-tooltip>
        </h1>
      </div>
      <div class="right-actions">
        <el-button :icon="Refresh" :loading="loading" :disabled="!currentProjectId" @click="refreshAll">刷新</el-button>
        <el-button :icon="FolderAdd" :disabled="!currentProjectId" @click="onCreateFolder">新建文件夹</el-button>
        <el-button type="primary" :icon="UploadFilled" :loading="uploading" :disabled="!currentProjectId" @click="pickFiles">
          上传文档
        </el-button>
      </div>
    </div>

    <!-- 隐藏的文件选择框（多选） -->
    <input ref="fileInput" type="file" multiple class="hidden-input" @change="onFilesPicked" />

    <div v-if="!currentProjectId" class="empty-tip">
      <el-empty description="请先在顶栏选择项目，再管理知识库文档" />
    </div>

    <div v-else class="layout">
      <!-- 左侧：文件夹树 -->
      <aside class="tree-pane">
        <div class="pane-header">
          <span class="pane-title">
            <el-icon><Files /></el-icon>
            <span>文件夹</span>
          </span>
          <el-button type="primary" :icon="FolderAdd" title="在当前目录新建文件夹" @click="onCreateFolder">
            新建
          </el-button>
        </div>
        <div v-loading="treeLoading" class="tree-body">
          <el-tree
            ref="treeRef"
            :data="treeData"
            :props="{ label: 'name', children: 'children' }"
            node-key="id"
            :current-node-key="currentKey"
            :default-expanded-keys="[ROOT_KEY]"
            :expand-on-click-node="false"
            :filter-node-method="filterTreeNode"
            highlight-current
            empty-text="暂无文件夹"
            @node-click="onNodeClick"
          >
            <template #default="{ data }">
              <span class="tree-row">
                <el-icon class="row-icon dir"><FolderOpened /></el-icon>
                <span class="row-name">{{ data.name }}</span>
              </span>
            </template>
          </el-tree>
        </div>
      </aside>

      <!-- 右侧：当前目录下的文件列表（搜索时显示全库搜索结果） -->
      <main class="list-pane" v-loading="searching ? searchLoading : loading">
        <div class="pane-toolbar">
          <template v-if="!searching">
            <el-breadcrumb separator="/">
              <el-breadcrumb-item v-for="(b, i) in breadcrumbs" :key="`${i}-${b.path}`">
                <span class="crumb" :class="{ link: i < breadcrumbs.length - 1 }" @click="goTo(b.path)">{{ b.name }}</span>
              </el-breadcrumb-item>
            </el-breadcrumb>
          </template>
          <span v-else class="search-label">搜索「{{ searchKeyword.trim() }}」的结果（全库）</span>
          <span class="grow" />
          <el-input
            v-model="searchKeyword"
            class="search-input"
            size="small"
            clearable
            :prefix-icon="Search"
            placeholder="搜索文件夹和文件"
            :disabled="!currentProjectId"
          />
          <span class="meta-text">{{ searching ? `搜索到 ${rows.length} 项` : `${rows.length} 项` }}</span>
        </div>

        <el-table v-if="rows.length" :data="rows" stripe border height="100%">
          <el-table-column label="名称" min-width="280">
            <template #default="{ row }">
              <span class="name-cell" :class="{ 'is-dir': row.type === 'dir' }" @click="row.type === 'dir' && enterDir(row)">
                <el-icon class="row-icon" :class="row.type === 'dir' ? 'dir' : 'file'">
                  <FolderOpened v-if="row.type === 'dir'" />
                  <Document v-else />
                </el-icon>
                <span class="name-text">{{ row.name }}</span>
              </span>
            </template>
          </el-table-column>
          <el-table-column v-if="searching" label="位置" min-width="200" show-overflow-tooltip>
            <template #default="{ row }">{{ row.path }}</template>
          </el-table-column>
          <el-table-column label="类型" width="100">
            <template #default="{ row }">
              <el-tag size="small" effect="plain" :type="row.type === 'dir' ? 'warning' : 'info'">
                {{ row.type === 'dir' ? '文件夹' : '文档' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="扩展名" width="110">
            <template #default="{ row }">{{ row.extension || '-' }}</template>
          </el-table-column>
          <el-table-column label="大小" width="120">
            <template #default="{ row }">{{ row.type === 'dir' ? '-' : formatSize(row.size) }}</template>
          </el-table-column>
          <el-table-column label="修改时间" width="170">
            <template #default="{ row }">{{ formatTime(row.modifiedAt) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="180" fixed="right">
            <template #default="{ row }">
              <div class="row-actions">
                <el-button v-if="row.type === 'dir'" size="small" :icon="FolderOpened" @click="enterDir(row)">进入</el-button>
                <el-button size="small" type="danger" :icon="Delete" @click="onDelete(row)">删除</el-button>
              </div>
            </template>
          </el-table-column>
        </el-table>

        <el-empty
          v-else
          :description="searching ? '没有匹配的文件夹或文件' : '当前目录还没有内容，上传第一个文档吧'"
        />
      </main>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { storeToRefs } from 'pinia'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { knowledgeApi } from '../../../api/knowledge.js'
import {
  Refresh, FolderAdd, UploadFilled, InfoFilled,
  Files, FolderOpened, Document, Delete, Search,
} from '@element-plus/icons-vue'

const projectStore = useCurrentProjectStore()
const { currentProject } = storeToRefs(projectStore)
const currentProjectId = computed(() => projectStore.currentProjectId || '')

// 左侧树的根节点 key（知识库根目录本身不对应磁盘路径，用一个固定 key 占位）
const ROOT_KEY = '__root__'

const treeNodes = ref([])   // 后端返回的目录树（只含目录）
const totalFiles = ref(0)   // 全库文档数
const dirs = ref([])        // 当前目录下的文件夹
const files = ref([])       // 当前目录下的文档
const currentPath = ref('') // 当前所在目录（相对知识库根；'' = 根目录）
const loading = ref(false)
const treeLoading = ref(false)
const uploading = ref(false)
const fileInput = ref()
const treeRef = ref()

// 全库搜索（名称关键字）：搜索时右侧列表换成搜索结果、左侧树同步过滤文件夹
const searchKeyword = ref('')
const searchDirs = ref([])
const searchFiles = ref([])
const searchLoading = ref(false)
const searching = computed(() => !!searchKeyword.value.trim())

const currentKey = computed(() => (currentPath.value === '' ? ROOT_KEY : currentPath.value))

/** 后端目录树 → el-tree 数据（id 用相对路径，天然唯一） */
function buildTreeNodes(nodes) {
  return (nodes || []).map((n) => ({
    id: n.path,
    name: n.name,
    path: n.path,
    children: buildTreeNodes(n.children || []),
  }))
}

const treeData = computed(() => [{
  id: ROOT_KEY,
  name: 'AI-知识库',
  path: '',
  children: buildTreeNodes(treeNodes.value),
}])

/** 右侧列表：目录在前、文件在后（搜索时换成搜索结果） */
const rows = computed(() =>
  searching.value
    ? [...searchDirs.value, ...searchFiles.value]
    : [...dirs.value, ...files.value],
)

/** 面包屑：知识库根 + 当前路径的每一段 */
const breadcrumbs = computed(() => {
  const out = [{ name: 'AI-知识库', path: '' }]
  let acc = ''
  for (const seg of currentPath.value.split('/').filter(Boolean)) {
    acc = acc ? `${acc}/${seg}` : seg
    out.push({ name: seg, path: acc })
  }
  return out
})

// ============================================================
// 读取
// ============================================================

async function loadTree() {
  if (!currentProjectId.value) {
    treeNodes.value = []
    totalFiles.value = 0
    return
  }
  treeLoading.value = true
  try {
    const r = await knowledgeApi.tree(currentProjectId.value)
    if (r.ok) {
      treeNodes.value = r.data?.nodes || []
      totalFiles.value = r.data?.totalFiles || 0
    } else {
      treeNodes.value = []
      totalFiles.value = 0
      ElMessage.error(r.message || '加载文件夹树失败')
    }
  } finally {
    treeLoading.value = false
  }
}

async function loadList() {
  if (!currentProjectId.value) {
    dirs.value = []
    files.value = []
    return
  }
  loading.value = true
  try {
    const r = await knowledgeApi.list(currentProjectId.value, currentPath.value)
    if (r.ok) {
      dirs.value = r.data?.dirs || []
      files.value = r.data?.files || []
    } else {
      dirs.value = []
      files.value = []
      ElMessage.error(r.message || '加载文件列表失败')
    }
  } finally {
    loading.value = false
  }
}

async function refreshAll() {
  await Promise.all([loadTree(), loadList()])
}

// ============================================================
// 全库搜索（文件夹 + 文件）
// ============================================================

let searchTimer = null

// 关键字变化：左侧树同步过滤文件夹；右侧防抖 300ms 后查全库搜索
watch(searchKeyword, (kw) => {
  clearTimeout(searchTimer)
  const q = kw.trim()
  treeRef.value?.filter(q)
  if (!q) {
    searchDirs.value = []
    searchFiles.value = []
    return
  }
  searchTimer = setTimeout(runSearch, 300)
})

/** 左侧树的文件夹名过滤（不区分大小写） */
function filterTreeNode(value, data) {
  if (!value) return true
  return data.name.toLowerCase().includes(String(value).toLowerCase())
}

async function runSearch() {
  const q = searchKeyword.value.trim()
  if (!q || !currentProjectId.value) return
  searchLoading.value = true
  try {
    const r = await knowledgeApi.search(currentProjectId.value, q)
    if (r.ok) {
      searchDirs.value = r.data?.dirs || []
      searchFiles.value = r.data?.files || []
      if (r.data?.truncated) ElMessage.warning('匹配结果较多，仅显示前 200 条')
    } else {
      searchDirs.value = []
      searchFiles.value = []
      ElMessage.error(r.message || '搜索失败')
    }
  } finally {
    searchLoading.value = false
  }
}

/** 清空搜索：右侧回到当前目录列表，左侧树取消过滤 */
function clearSearch() {
  searchKeyword.value = ''
}

// ============================================================
// 导航
// ============================================================

function onNodeClick(data) {
  currentPath.value = data.path || ''
  clearSearch()
  loadList()
}

function enterDir(row) {
  currentPath.value = row.path
  clearSearch()
  loadList()
}

function goTo(path) {
  currentPath.value = path
  clearSearch()
  loadList()
}

// ============================================================
// 新建文件夹
// ============================================================

async function onCreateFolder() {
  if (!currentProjectId.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  let name = ''
  try {
    const { value } = await ElMessageBox.prompt('请输入文件夹名称', '新建文件夹', {
      inputValue: '',
      inputValidator: (v) => {
        const n = (v || '').trim()
        if (!n) return '文件夹名称不能为空'
        if (/[\\/:*?"<>|]/.test(n)) return '名称不能包含 / \\ : * ? " < > | 等字符'
        return true
      },
    })
    name = (value || '').trim()
  } catch {
    return  // 用户取消
  }
  if (!name) return

  const r = await knowledgeApi.mkdir(currentProjectId.value, {
    parent_path: currentPath.value,
    folder_name: name,
  })
  if (r.ok) {
    ElMessage.success('文件夹创建成功')
    refreshAll()
  } else {
    ElMessage.error(r.message || '创建失败')
  }
}

// ============================================================
// 上传文档
// ============================================================

function pickFiles() {
  if (!currentProjectId.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  fileInput.value?.click()
}

async function onFilesPicked(e) {
  const input = e.target
  const files = Array.from(input.files || [])
  input.value = ''   // 清空，允许连续选同一个文件
  if (!files.length) return

  uploading.value = true
  try {
    const r = await knowledgeApi.upload(currentProjectId.value, {
      path: currentPath.value,
      files,
    })
    if (r.ok) {
      ElMessage.success(`已上传 ${r.data?.count ?? files.length} 个文档`)
      refreshAll()
    } else {
      ElMessage.error(r.message || '上传失败')
    }
  } finally {
    uploading.value = false
  }
}

// ============================================================
// 删除
// ============================================================

async function onDelete(row) {
  const isDir = row.type === 'dir'
  const tip = isDir
    ? `确认删除文件夹「${row.name}」？文件夹必须为空，否则删除失败。`
    : `确认删除文档「${row.name}」？删除后磁盘上的文件也会被移除。`
  try {
    await ElMessageBox.confirm(tip, '删除确认', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return  // 用户取消
  }

  const r = await knowledgeApi.remove(currentProjectId.value, row.path)
  if (r.ok) {
    ElMessage.success('删除成功')
    refreshAll()
    // 搜索模式下删完把结果一并刷新，避免列表里还留着已删除的条目
    if (searching.value) runSearch()
  } else {
    ElMessage.error(r.message || '删除失败')
  }
}

// ============================================================
// 工具
// ============================================================

function formatSize(n) {
  if (n === undefined || n === null) return '-'
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}

function formatTime(ms) {
  if (!ms) return '-'
  const d = new Date(ms)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

// 切换项目 → 回到知识库根目录并重新加载
watch(() => projectStore.currentProjectId, (v) => {
  currentPath.value = ''
  clearSearch()
  if (v) refreshAll()
  else {
    treeNodes.value = []
    totalFiles.value = 0
    dirs.value = []
    files.value = []
  }
})

onMounted(refreshAll)
</script>

<style scoped>
/* 页面根：占满布局分配的高度，让 .layout 内部自行滚动（进入页面无整页滚动条） */
.kb-page {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

/* 操作栏：标题 + 提示（左） / 按钮组（右），细分割线（与「AI-动态函数」同款） */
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
.page-title .hint-icon {
  font-size: 16px;
  color: var(--color-text-3);
  cursor: help;
  transition: var(--transition);
}
.page-title .hint-icon:hover { color: var(--color-primary); }
.right-actions { display: flex; gap: 8px; margin-left: auto; }

.hidden-input { display: none; }
.empty-tip { margin-top: 40px; }

.layout {
  display: flex;
  gap: 12px;
  flex: 1;
  min-height: 0;
}

/* 左侧文件夹树 */
.tree-pane {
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
  display: flex; align-items: center; gap: 6px;
  font-size: 14px; font-weight: 600; color: var(--color-text);
}
.tree-body {
  flex: 1;
  overflow-y: auto;
  padding: 6px;
}
.tree-row {
  display: flex; align-items: center; gap: 6px;
  min-width: 0;
  font-size: 13px;
}
.row-icon.dir { color: var(--color-primary); }
.row-icon.file { color: var(--color-text-3); }
.row-name {
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
:deep(.el-tree-node__content) { height: 30px; border-radius: var(--radius-sm); }
:deep(.el-tree-node__content:hover) { background: rgba(0, 212, 255, 0.06); }
:deep(.el-tree-node.is-current > .el-tree-node__content) {
  background: rgba(0, 212, 255, 0.12);
}

/* 右侧文件列表 */
.list-pane {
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
.meta-text { font-size: 12px; color: var(--color-text-3); }
.search-input { width: 220px; flex: none; }
.search-label { font-size: 13px; color: var(--color-text-2); }
.crumb { color: var(--color-text-3); }
.crumb.link { cursor: pointer; }
.crumb.link:hover { color: var(--color-primary); }
:deep(.el-breadcrumb__inner) { color: var(--color-text-3); }

.name-cell {
  display: flex; align-items: center; gap: 8px;
  min-width: 0;
}
.name-cell.is-dir { cursor: pointer; }
.name-cell.is-dir:hover .name-text { color: var(--color-primary); }
.name-text {
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

/* 操作列：左对齐小号按钮组 */
.row-actions {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
}
</style>
