<template>
  <div class="workspace-page" @click="closeContextMenu">
    <div class="page-header">
      <h1>工作空间</h1>
      <div class="header-meta">
        <el-tag v-if="project" type="success" size="small">当前项目</el-tag>
        <span v-if="project" class="project-name">{{ project.name }}</span>
        <el-tag v-if="project && project.isDefault" type="warning" size="small">默认</el-tag>
        <span v-else-if="!project" class="project-name empty">未选择项目</span>
      </div>
    </div>

    <!-- 未选项目：引导 -->
    <div v-if="!project" class="empty">
      <el-empty description="请先到「项目列表」选择一个当前项目">
        <el-button type="primary" @click="goProjectCenter">前往项目列表</el-button>
      </el-empty>
    </div>

    <div v-else class="content">
      <!-- 文件树 + 预览 -->
      <div v-loading="loading" class="tree-card">
        <div class="tree-header">
          <el-icon><Files /></el-icon>
          <span class="tree-title">文件树</span>
          <span class="tree-meta" v-if="treeData.length">
            根目录存在 · 共 {{ totalNodeCount }} 个节点
          </span>
          <span class="tree-meta" v-else-if="!loading">
            <el-icon class="warn-icon"><WarningFilled /></el-icon>
            工作空间目录为空
          </span>

          <div class="tree-tools">
            <el-input
              v-model="keyword"
              placeholder="搜索文件名..."
              clearable
              size="small"
              class="search-input"
            >
              <template #prefix><el-icon><Search /></el-icon></template>
            </el-input>
            <el-button-group>
              <el-button :icon="Refresh" size="small" :loading="loading" :disabled="!project" @click="refreshAll" title="刷新文件树">刷新</el-button>
              <el-button size="small" @click="expandAll">展开</el-button>
              <el-button size="small" @click="collapseAll">折叠</el-button>
              <el-button
                type="primary"
                plain
                :icon="Plus"
                size="small"
                :loading="initing"
                @click="onInit"
                title="在工作空间下创建预置目录"
              >
                {{ initing ? '初始化中…' : '初始化预置目录' }}
              </el-button>
            </el-button-group>
          </div>
        </div>

        <div class="tree-body">
          <!-- 左侧：树 -->
          <aside
            class="tree-pane"
            :class="{ 'is-drop-target': dragOverPath, 'is-drop-active': dragActive, 'is-collapsed': treeCollapsed }"
            v-show="!treeCollapsed"
            :data-target-path="dragOverPath || '工作空间根'"
            @dragenter.prevent.stop="onTreeDragEnter"
            @dragover.prevent.stop="onTreeDragOver"
            @dragleave.prevent.stop="onTreeDragLeave"
            @drop.prevent.stop="onTreeDrop"
          >
            <el-tree
              ref="treeRef"
              :data="treeData"
              :props="{ label: 'name', children: 'children' }"
              node-key="key"
              :default-expanded-keys="defaultExpanded"
              :filter-node-method="filterNode"
              :expand-on-click-node="false"
              highlight-current
              @node-click="onNodeClick"
              @node-contextmenu="onNodeContextmenu"
              class="file-tree"
              empty-text="空目录"
            >
              <template #default="{ data }">
                <span class="tree-row" :class="{ 'is-preset': isPresetPath(nodePath(data)) }">
                  <el-icon v-if="data.type === 'dir'" class="row-icon dir"><FolderOpened /></el-icon>
                  <el-icon v-else class="row-icon file"><Document /></el-icon>
                  <span class="row-name">{{ data.name }}</span>
                  <el-tag v-if="data.type === 'file' && data.extension" size="small" type="info" effect="plain" class="row-tag">
                    {{ data.extension }}
                  </el-tag>
                </span>
              </template>
            </el-tree>
          </aside>

          <!-- 折叠/展开文件树手柄 -->
          <button
            class="tree-collapse-handle"
            :title="treeCollapsed ? '展开文件树' : '收起文件树'"
            @click="treeCollapsed = !treeCollapsed"
          >
            <el-icon><Expand v-if="treeCollapsed" /><Fold v-else /></el-icon>
          </button>

          <!-- 右侧：预览 / 编辑 -->
          <main class="preview-pane">
            <div v-if="!selected" class="placeholder">
              <el-icon class="placeholder-icon"><Files /></el-icon>
              <p class="placeholder-text">从左侧选择一个文件或目录</p>
            </div>

            <!-- 目录详情 -->
            <div v-else-if="selected.type === 'dir'" class="dir-detail">
              <h2 class="detail-title">
                <el-icon><FolderOpened /></el-icon>
                <span>{{ selected.name }}</span>
                <el-tag v-if="isPresetPath(selectedPath)" type="warning" size="small" effect="plain">预置</el-tag>
              </h2>
              <el-descriptions :column="1" border>
                <el-descriptions-item label="类型">目录</el-descriptions-item>
                <el-descriptions-item label="路径">
                  <code class="mono">{{ selectedPath }}</code>
                </el-descriptions-item>
                <el-descriptions-item label="直接子项数">{{ (selected.children || []).length }}</el-descriptions-item>
                <el-descriptions-item label="总大小">
                  {{ totalNodeCountIn(selected) }} 个子项
                </el-descriptions-item>
              </el-descriptions>
            </div>

            <!-- 文件详情 -->
            <div v-else class="file-detail">
              <div class="file-toolbar">
                <h2 class="detail-title">
                  <el-icon><Document /></el-icon>
                  <span>{{ selected.name }}</span>
                  <el-tag size="small" type="info" effect="plain">{{ selected.extension || '无后缀' }}</el-tag>
                  <el-tag v-if="convertType" size="small" type="warning" effect="plain">convert: {{ convertType }}</el-tag>
                </h2>
                <div class="file-actions">
                  <el-button size="small" :icon="Download" @click="onDownload">下载</el-button>
                  <el-button size="small" :icon="Edit" @click="openRename">重命名</el-button>
                  <el-button
                    v-if="!isPresetPath(selectedPath)"
                    size="small"
                    :icon="Promotion"
                    @click="openMove"
                  >移动到...</el-button>
                  <el-button
                    v-if="!isPresetPath(selectedPath)"
                    size="small"
                    :icon="Delete"
                    type="danger"
                    @click="onDelete"
                  >删除</el-button>
                  <el-divider direction="vertical" />
                  <el-button-group>
                    <el-button
                      size="small"
                      :type="forceMode === 'force-md' ? 'primary' : ''"
                      :disabled="forceMode === 'force-md'"
                      @click="setForceMode('force-md')"
                    >强制 MD 打开</el-button>
                    <el-button
                      size="small"
                      :type="forceMode === 'force-source' ? 'primary' : ''"
                      :disabled="forceMode === 'force-source'"
                      @click="setForceMode('force-source')"
                    >强制源码</el-button>
                    <el-button
                      v-if="forceMode !== 'auto'"
                      size="small"
                      @click="setForceMode('auto')"
                    >自动</el-button>
                  </el-button-group>
                </div>
              </div>

              <div v-loading="loadingFile" class="file-body">
                <el-descriptions :column="4" border class="file-meta">
                  <el-descriptions-item label="路径" :span="4">
                    <code class="mono">{{ selectedPath }}</code>
                  </el-descriptions-item>
                  <el-descriptions-item label="大小">{{ formatSize(fileMeta.size) }}</el-descriptions-item>
                  <el-descriptions-item label="修改时间">{{ formatTime(fileMeta.modifiedAt) }}</el-descriptions-item>
                  <el-descriptions-item label="编码">{{ fileMeta.encoding || '-' }}</el-descriptions-item>
                  <el-descriptions-item label="类型">
                    {{ fileMeta.isText ? '文本' : '二进制' }}
                  </el-descriptions-item>
                </el-descriptions>

                <div v-if="fileError" class="file-error">
                  <el-alert :title="fileError" type="error" show-icon :closable="false" />
                </div>

                <!-- 专属视图：apidoc / apitest / uitest / mindmap -->
                <ApidocView
                  v-else-if="effectiveRender === 'apidoc'"
                  :path="selectedPath"
                  :content="fileMeta.content || ''"
                  :key="specialEditorKey"
                  class="file-viewer"
                  @save="onSaveFile"
                />
                <ApitestView
                  v-else-if="effectiveRender === 'apitest'"
                  :path="selectedPath"
                  :content="fileMeta.content || ''"
                  :key="specialEditorKey"
                  class="file-viewer"
                  @save="onSaveFile"
                />
                <UitestView
                  v-else-if="effectiveRender === 'uitest'"
                  :path="selectedPath"
                  :content="fileMeta.content || ''"
                  :key="specialEditorKey"
                  class="file-viewer"
                  @save="onSaveFile"
                />
                <MindmapView
                  v-else-if="effectiveRender === 'mindmap'"
                  :path="selectedPath"
                  :content="fileMeta.content || ''"
                  :key="specialEditorKey"
                  class="file-viewer"
                  @save="onSaveFile"
                />

                <!-- MD 编辑器 -->
                <MarkdownEditor
                  v-else-if="effectiveRender === 'markdown'"
                  :path="selectedPath"
                  :content="fileMeta.content || ''"
                  :key="editorKey"
                  class="file-viewer"
                  @save="onSaveFile"
                />

                <!-- 代码编辑器 -->
                <CodeEditor
                  v-else-if="effectiveRender === 'code'"
                  :path="selectedPath"
                  :content="fileMeta.content || ''"
                  :extension="selected.extension || ''"
                  :key="editorKey"
                  class="file-viewer"
                  @save="onSaveFile"
                />

                <!-- HTML 预览 -->
                <HtmlViewer
                  v-else-if="effectiveRender === 'html'"
                  :path="selectedPath"
                  :content="fileMeta.content || ''"
                  :meta="fileMeta"
                  class="file-viewer"
                />

                <!-- 图片 -->
                <ImageViewer
                  v-else-if="effectiveRender === 'image'"
                  :path="selectedPath"
                  :project-id="project.id"
                  :meta="fileMeta"
                  class="file-viewer"
                />

                <!-- 只读文本 -->
                <div v-else-if="fileMeta.isText" class="text-preview">
                  <pre class="mono"><code>{{ fileMeta.content }}</code></pre>
                </div>

                <!-- 二进制 -->
                <div v-else class="binary-preview">
                  <el-alert
                    title="二进制文件，无法预览"
                    type="info"
                    :description="`共 ${formatSize(fileMeta.size)}（base64 编码：${fileMeta.content?.length || 0} 字符）`"
                    show-icon
                    :closable="false"
                  />
                </div>
              </div>
            </div>
          </main>
        </div>
      </div>
    </div>

    <!-- 右键菜单（文件夹）：teleport 到 body，避免被滚动容器/卡片裁剪 -->
    <teleport to="body">
      <ul
        v-if="ctxMenu.visible && ctxMenu.target?.type === 'dir'"
        class="ctx-menu"
        :style="{ top: ctxMenu.y + 'px', left: ctxMenu.x + 'px' }"
        @click.stop
      >
        <li class="ctx-item" @click="ctxUpload"><el-icon><UploadFilled /></el-icon>上传文件</li>
        <li class="ctx-item" @click="ctxCreateFile"><el-icon><DocumentAdd /></el-icon>新建文件</li>
        <li class="ctx-item" @click="ctxCreateFolder"><el-icon><FolderAdd /></el-icon>新建文件夹</li>
        <li class="ctx-item" :class="{ disabled: isPresetPath(ctxMenu.target?.fullPath) }" @click="ctxDownload">
          <el-icon><Folder /></el-icon>下载到本地 (zip)
        </li>
        <li class="ctx-divider"></li>
        <li class="ctx-item" :class="{ disabled: isPresetPath(ctxMenu.target?.fullPath) }" @click="ctxRename">
          <el-icon><Edit /></el-icon>重命名
        </li>
        <li class="ctx-item" :class="{ disabled: isPresetPath(ctxMenu.target?.fullPath) }" @click="ctxMove">
          <el-icon><Promotion /></el-icon>移动到...
        </li>
        <li class="ctx-item" @click="ctxRefreshSubtree"><el-icon><Refresh /></el-icon>刷新</li>
        <li class="ctx-divider"></li>
        <li class="ctx-item danger" :class="{ disabled: isPresetPath(ctxMenu.target?.fullPath) }" @click="ctxDelete">
          <el-icon><Delete /></el-icon>删除
        </li>
      </ul>

      <!-- 右键菜单（文件） -->
      <ul
        v-if="ctxMenu.visible && ctxMenu.target?.type === 'file'"
        class="ctx-menu"
        :style="{ top: ctxMenu.y + 'px', left: ctxMenu.x + 'px' }"
        @click.stop
      >
        <li class="ctx-item" @click="ctxOpen"><el-icon><View /></el-icon>打开</li>
        <li class="ctx-item" @click="ctxDownload"><el-icon><Download /></el-icon>下载</li>
        <li class="ctx-divider"></li>
        <li class="ctx-item" @click="ctxRename"><el-icon><Edit /></el-icon>重命名</li>
        <li class="ctx-item" @click="ctxMove"><el-icon><Promotion /></el-icon>移动到...</li>
        <li class="ctx-item" :class="{ disabled: isPresetPath(ctxMenu.target?.fullPath) }" @click="ctxDelete">
          <el-icon><Delete /></el-icon>删除
        </li>
      </ul>
    </teleport>

    <!-- 弹窗们：仅在选中项目时渲染（避免 projectId=undefined 警告） -->
    <template v-if="project">
      <CreateFolderDialog
        v-model="dialogs.createFolder"
        :project-id="project.id"
        :parent-path="dialogCtx.parentPath"
        @created="onCreated"
      />
      <CreateFileDialog
        v-model="dialogs.createFile"
        :project-id="project.id"
        :parent-path="dialogCtx.parentPath"
        @created="onCreated"
      />
      <RenameDialog
        v-model="dialogs.rename"
        :project-id="project.id"
        :path="dialogCtx.path"
        :old-name="dialogCtx.oldName"
        :is-file="dialogCtx.isFile"
        @renamed="onRenamed"
      />
      <MoveDialog
        v-model="dialogs.move"
        :project-id="project.id"
        :source-path="dialogCtx.path"
        :is-source-dir="dialogCtx.isDir"
        :is-source-preset="isPresetPath(dialogCtx.path)"
        :dir-tree="dirTreeForDialog"
        @moved="onMoved"
      />
      <UploadDialog
        v-model="dialogs.upload"
        :project-id="project.id"
        :parent-path="dialogCtx.parentPath"
        @uploaded="onUploaded"
      />
    </template>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, watch, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  FolderOpened, Folder, CopyDocument, Files, Refresh, Plus, WarningFilled,
  Document, Search, Edit, Delete, Promotion, UploadFilled, DocumentAdd,
  FolderAdd, Download, View, Fold, Expand,
} from '@element-plus/icons-vue'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import {
  workspaceApi, triggerBrowserDownload,
} from '../../../api/workspace.js'

import MarkdownEditor from '../../../components/file-viewers/MarkdownEditor.vue'
import CodeEditor from '../../../components/file-viewers/CodeEditor.vue'
import ImageViewer from '../../../components/file-viewers/ImageViewer.vue'
import HtmlViewer from '../../../components/file-viewers/HtmlViewer.vue'
import ApidocView from '../../../components/file-viewers/ApidocView.vue'
import ApitestView from '../../../components/file-viewers/ApitestView.vue'
import UitestView from '../../../components/file-viewers/UitestView.vue'
import MindmapView from '../../../components/file-viewers/MindmapView.vue'
// SpecialView 占位组件已下线（被上面四个专属视图替代），如需保留旧版作为兜底可重新导入
// import SpecialView from '../../../components/file-viewers/SpecialView.vue'
import CreateFolderDialog from '../../../components/dialogs/CreateFolderDialog.vue'
import CreateFileDialog from '../../../components/dialogs/CreateFileDialog.vue'
import RenameDialog from '../../../components/dialogs/RenameDialog.vue'
import MoveDialog from '../../../components/dialogs/MoveDialog.vue'
import UploadDialog from '../../../components/dialogs/UploadDialog.vue'

const PRESETS = new Set([
  'AI-信息采集', 'AI-动态函数管理', 'AI-接口管理', 'AI-测试用例',
  'AI-环境变量', 'AI-自动化测试报告', 'AI-自动化测试用例',
  'AI-自动化测试编排', 'AI-自动化测试计划',
])

const router = useRouter()
const currentStore = useCurrentProjectStore()
const project = computed(() => currentStore.currentProject)

// === 文件树 ===
const treeRef = ref(null)
const treeData = ref([])
const dirTreeForDialog = computed(() => treeData.value)
const keyword = ref('')
const treeCollapsed = ref(false)   // 文件树向左折叠
const defaultExpanded = ref([])
const loading = ref(false)
const initing = ref(false)

// 拖拽上传状态
const dragActive = ref(false)        // 是否正在拖文件
const dragOverPath = ref('')          // 当前悬停的目标文件夹路径
const uploadingDnD = ref(false)
const uploadProgress = ref({ done: 0, total: 0 })

const totalNodeCount = computed(() => {
  let n = 0
  function walk(arr) {
    for (const x of arr || []) { n++; walk(x.children) }
  }
  walk(treeData.value)
  return n
})

function countByType(t) {
  let n = 0
  function walk(arr) {
    for (const x of arr || []) {
      if (x.type === t) n++
      walk(x.children)
    }
  }
  walk(treeData.value)
  return n
}

function matchSubtree(data, q) {
  // 自身或任一子孙节点命中即保留（否则父目录自身不匹配时整个子树会被隐藏）
  if ((data.name || '').toLowerCase().includes(q)) return true
  return (data.children || []).some(c => matchSubtree(c, q))
}

function filterNode(query, data) {
  if (!query) return true
  return matchSubtree(data, query.toLowerCase())
}

// 输入关键词即实时过滤，并自动展开命中路径上的目录
watch(keyword, (v) => {
  const t = treeRef.value
  if (!t) return
  t.filter(v)
  if (v) {
    const q = v.toLowerCase()
    Object.values(t.store.nodesMap).forEach(n => {
      if (n.data?.type === 'dir' && matchSubtree(n.data, q)) n.expanded = true
    })
  }
})

function nodeKey(n, parent) {
  return (parent ? parent + '/' : '') + n.name
}

function buildTreeForElTree(nodes, parentPath = '') {
  return nodes.map(n => {
    const k = nodeKey(n, parentPath)
    return {
      ...n,
      key: k,
      fullPath: k,
      children: buildTreeForElTree(n.children || [], k),
    }
  })
}

async function loadTree() {
  if (!project.value) {
    treeData.value = []
    return
  }
  loading.value = true
  try {
    const r = await workspaceApi.tree(project.value.id, { path: '', depth: 10 })
    treeData.value = buildTreeForElTree(r.nodes || [])
    defaultExpanded.value = treeData.value.map(n => n.key)
    await nextTick()
    if (keyword.value && treeRef.value) treeRef.value.filter(keyword.value)
  } finally {
    loading.value = false
  }
}

async function refreshAll() { await loadTree() }

function expandAll() {
  if (!treeRef.value) return
  const keys = []
  function walk(nodes) {
    for (const n of nodes) { keys.push(n.key); walk(n.children || []) }
  }
  walk(treeData.value)
  keys.forEach(k => treeRef.value.store.nodesMap[k] && (treeRef.value.store.nodesMap[k].expanded = true))
}

function collapseAll() {
  if (!treeRef.value) return
  Object.values(treeRef.value.store.nodesMap).forEach(n => { n.expanded = false })
}

// === 选中 ===
const selected = ref(null)
const selectedPath = computed(() => {
  if (!selected.value) return ''
  const p = selected.value.fullPath || nodePath(selected.value)
  return p
})
const loadingFile = ref(false)
const fileMeta = ref({
  name: '', path: '', size: 0, modifiedAt: 0, extension: '', isText: true, content: '', encoding: '',
})
const fileError = ref('')
const editorKey = ref(0)
const specialEditorKey = ref(0)

function nodePath(node) {
  if (!node) return ''
  if (node.fullPath) return node.fullPath
  return node.parentPath ? `${node.parentPath}/${node.name}` : node.name
}

async function onNodeClick(data) {
  selected.value = data
  forceMode.value = 'auto'
  fileError.value = ''
  if (data.type === 'file') {
    await loadFile(data)
  } else {
    fileMeta.value = { name: '', path: '', size: 0, modifiedAt: 0, extension: '', isText: true, content: '', encoding: '' }
  }
}

async function loadFile(data) {
  loadingFile.value = true
  try {
    const filePath = data.fullPath || nodePath(data)
    const r = await workspaceApi.readFile(project.value.id, filePath)
    if (!r.ok) {
      fileError.value = r.message || '读取文件失败'
      fileMeta.value = { name: '', path: '', size: 0, modifiedAt: 0, extension: '', isText: true, content: '', encoding: '' }
      return
    }
    fileMeta.value = r.file
    editorKey.value++
    specialEditorKey.value++
  } finally {
    loadingFile.value = false
  }
}

// === 渲染分发 ===
const forceMode = ref('auto')  // 'auto' | 'force-md' | 'force-source'

const IMAGE_EXTS = new Set(['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'svg'])
const MD_EXTS = new Set(['md', 'markdown'])
const HTML_EXTS = new Set(['html', 'htm'])
const CODE_EXTS = new Set([
  'py', 'js', 'ts', 'jsx', 'tsx', 'json', 'yaml', 'yml', 'css', 'scss', 'less',
  'xml', 'sh', 'bash', 'sql', 'java', 'c', 'cpp', 'go', 'rs', 'rb', 'php',
  'txt', 'conf', 'ini', 'log', 'env', 'vue',
])

const effectiveRender = computed(() => {
  if (!selected.value || selected.value.type !== 'file') return 'none'
  const ext = (selected.value.extension || '').toLowerCase()

  // 强制源码 → 走 markdown 编辑器（用户可手动编辑）
  if (forceMode.value === 'force-source') {
    if (MD_EXTS.has(ext)) return 'markdown'
    if (HTML_EXTS.has(ext)) return 'markdown'
    if (CODE_EXTS.has(ext)) return 'markdown'
    if (IMAGE_EXTS.has(ext)) return 'image'
    return 'markdown'
  }

  // 强制 MD → 也走 markdown 编辑器
  if (forceMode.value === 'force-md') return 'markdown'

  // convert 类型检测：命中专属视图（用户未强制源码时）
  if (convertType.value && ['apidoc','apitest','uitest','mindmap'].includes(convertType.value)) {
    return convertType.value
  }

  if (MD_EXTS.has(ext)) return 'markdown'
  if (HTML_EXTS.has(ext)) return 'html'
  if (IMAGE_EXTS.has(ext)) return 'image'
  if (CODE_EXTS.has(ext)) return 'code'
  return 'text'
})

// === frontmatter 解析 ===
function parseFrontmatter(content) {
  if (!content) return null
  // 简单解析：开头必须是 ---\n...\n---
  const m = content.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n?/)
  if (!m) return null
  const body = m[1]
  const out = {}
  for (const line of body.split(/\r?\n/)) {
    const kv = line.match(/^([\w-]+)\s*:\s*(.+)$/)
    if (kv) out[kv[1].trim()] = kv[2].trim().replace(/^['"]|['"]$/g, '')
  }
  return out
}

const convertType = computed(() => {
  if (!fileMeta.value.isText) return ''
  const fm = parseFrontmatter(fileMeta.value.content || '')
  if (!fm) return ''
  const c = (fm.convert || '').toLowerCase()
  if (['apidoc', 'apitest', 'uitest', 'mindmap'].includes(c)) return c
  return ''
})

function setForceMode(m) {
  forceMode.value = m
}

// === 工具 ===
function isPresetPath(rel) {
  if (!rel) return false
  // 仅当路径本身就是预置文件夹顶层时返回 true（不含其下子项）
  const norm = rel.replace(/\\/g, '/').replace(/^\/+|\/+$/g, '')
  return PRESETS.has(norm)
}

function isUnderPreset(rel) {
  if (!rel) return false
  const first = rel.replace(/\\/g, '/').replace(/^\/+|\/+$/g, '').split('/', 1)[0]
  return PRESETS.has(first)
}

function formatSize(b) {
  if (!b) return '0 B'
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  return `${(b / 1024 / 1024).toFixed(2)} MB`
}

function formatTime(ts) {
  if (!ts) return '-'
  const d = new Date(ts)
  const p = n => (n < 10 ? '0' + n : '' + n)
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

function totalNodeCountIn(n) {
  let c = 0
  function walk(arr) { for (const x of arr || []) { c++; walk(x.children) } }
  walk(n?.children || [])
  return c
}

function goProjectCenter() { router.push({ name: 'ProjectCenterList' }) }

async function onInit() {
  if (!project.value) return
  try {
    await ElMessageBox.confirm(
      `将在「${project.value.workspacePath}」下创建预置目录，已存在的目录会跳过。`,
      '初始化工作空间',
      { confirmButtonText: '初始化', cancelButtonText: '取消' }
    )
  } catch { return }
  initing.value = true
  try {
    const r = await workspaceApi.init(project.value.id)
    if (!r.ok) { ElMessage.error(r.message || '初始化失败'); return }
    ElMessage.success(
      r.created.length ? `已新建 ${r.created.length} 个目录（共 ${r.total} 项）` : `所有 ${r.total} 个目录均已存在`
    )
    await loadTree()
  } finally {
    initing.value = false
  }
}

// === 保存文件 ===
async function onSaveFile({ path, content }) {
  const r = await workspaceApi.saveFile(project.value.id, { path, content })
  if (!r.ok) {
    ElMessage.error(r.message || '保存失败')
    throw new Error(r.message || 'save failed')
  }
  ElMessage.success(`已保存「${r.item.name}」`)
  // 刷新本地 fileMeta，但不重新读取整个文件（避免丢失编辑器状态）
  fileMeta.value = {
    ...fileMeta.value,
    size: r.item.size,
    modifiedAt: r.item.modifiedAt,
    content,
    encoding: 'utf-8',
    isText: true,
  }
  await loadTree()
}

// === 下载 ===
async function onDownload() {
  if (!selected.value) return
  const r = await workspaceApi.download(project.value.id, selectedPath.value)
  if (!r.ok) { ElMessage.error(r.message || '下载失败'); return }
  triggerBrowserDownload(r.blob, r.filename)
  ElMessage.success(`已下载「${r.filename}」`)
}

// === 重命名 / 移动 / 删除 ===
function openRename() {
  if (!selected.value) return
  dialogCtx.path = selectedPath.value
  dialogCtx.oldName = selected.value.name
  dialogCtx.isFile = selected.value.type === 'file'
  dialogs.rename = true
}
function openMove() {
  if (!selected.value) return
  dialogCtx.path = selectedPath.value
  dialogCtx.isDir = selected.value.type === 'dir'
  dialogs.move = true
}

async function onDelete() {
  if (!selected.value) return
  const path = selectedPath.value
  const name = selected.value.name
  const type = selected.value.type
  let msg = `确定要删除「${name}」吗？`
  if (type === 'dir') msg = `确定要删除目录「${name}」吗？目录必须为空，否则删除失败。`
  if (isPresetPath(path)) {
    ElMessage.warning('预置文件夹不可删除')
    return
  }
  try {
    await ElMessageBox.confirm(msg, `删除${type === 'dir' ? '目录' : '文件'}`, {
      confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning',
    })
  } catch { return }
  const r = await workspaceApi.delete(project.value.id, path)
  if (!r.ok) { ElMessage.error(r.message || '删除失败'); return }
  ElMessage.success('已删除')
  selected.value = null
  fileMeta.value = { name: '', path: '', size: 0, modifiedAt: 0, extension: '', isText: true, content: '', encoding: '' }
  await loadTree()
}

// === 右键菜单 ===
const ctxMenu = reactive({ visible: false, x: 0, y: 0, target: null })

async function onNodeContextmenu(event, data, node) {
  event.preventDefault()
  const tree = treeRef.value
  if (tree) tree.setCurrentKey(data.key)
  ctxMenu.visible = true
  ctxMenu.x = event.clientX
  ctxMenu.y = event.clientY
  ctxMenu.target = data
  // 渲染后按菜单实际尺寸校正位置：底部溢出上翻、右侧溢出左收
  await nextTick()
  const el = document.body.querySelector(':scope > .ctx-menu')
  if (!el) return
  const rect = el.getBoundingClientRect()
  if (ctxMenu.y + rect.height > window.innerHeight - 8) {
    ctxMenu.y = Math.max(8, window.innerHeight - rect.height - 8)
  }
  if (ctxMenu.x + rect.width > window.innerWidth - 8) {
    ctxMenu.x = Math.max(8, window.innerWidth - rect.width - 8)
  }
}

function closeContextMenu() { ctxMenu.visible = false }

// === 拖拽上传（从操作系统拖文件到文件夹） ===
function _hasFiles(dt) {
  if (!dt) return false
  if (dt.types) {
    for (const t of dt.types) if (t === 'Files') return true
  }
  return false
}

function onTreeDragEnter(e) {
  if (!_hasFiles(e.dataTransfer)) return
  dragActive.value = true
  // 找到鼠标下的 el-tree-node，取其 data
  const nodeEl = e.target?.closest?.('.el-tree-node')
  if (nodeEl) {
    const key = nodeEl.getAttribute('data-key') || ''
    dragOverPath.value = key
  } else {
    dragOverPath.value = ''  // 拖到根目录（空字符串表示工作空间根）
  }
}

function onTreeDragOver(e) {
  if (!_hasFiles(e.dataTransfer)) return
  e.dataTransfer.dropEffect = 'copy'
  // 持续更新目标
  const nodeEl = e.target?.closest?.('.el-tree-node')
  if (nodeEl) dragOverPath.value = nodeEl.getAttribute('data-key') || ''
  // 不阻止 onTreeDragEnter 已经设的状态
}

function onTreeDragLeave(e) {
  // 仅当真正离开 tree-pane 时清除
  if (!e.relatedTarget || !e.currentTarget.contains(e.relatedTarget)) {
    dragActive.value = false
    dragOverPath.value = ''
  }
}

async function onTreeDrop(e) {
  if (!_hasFiles(e.dataTransfer)) return
  dragActive.value = false
  const targetPath = dragOverPath.value
  dragOverPath.value = ''

  const items = Array.from(e.dataTransfer.files || [])
  if (!items.length) { ElMessage.warning('没有可上传的文件'); return }
  if (!project.value) { ElMessage.warning('请先选择项目'); return }

  uploadingDnD.value = true
  uploadProgress.value = { done: 0, total: items.length }
  const loadingMsg = ElMessage.info(`正在上传 ${items.length} 个文件到「${targetPath || '工作空间根'}」…`)
  try {
    const r = await workspaceApi.upload(project.value.id, {
      parentPath: targetPath,
      files: items,
      overwrite: false,
    })
    if (!r.ok) {
      ElMessage.error(r.message || '上传失败')
    } else {
      ElMessage.success(`已上传 ${r.count} 个文件`)
      await loadTree()
    }
  } finally {
    uploadingDnD.value = false
    loadingMsg.close()
  }
}

// 右键动作
function ctxCreateFolder() {
  if (!ctxMenu.target) return
  closeContextMenu()
  dialogCtx.parentPath = ctxMenu.target.fullPath
  dialogs.createFolder = true
}
function ctxCreateFile() {
  if (!ctxMenu.target) return
  closeContextMenu()
  dialogCtx.parentPath = ctxMenu.target.fullPath
  dialogs.createFile = true
}
function ctxUpload() {
  if (!ctxMenu.target) return
  closeContextMenu()
  dialogCtx.parentPath = ctxMenu.target.fullPath
  dialogs.upload = true
}
function ctxDownload() {
  closeContextMenu()
  if (!ctxMenu.target) return
  const path = ctxMenu.target.fullPath
  workspaceApi.download(project.value.id, path).then(r => {
    if (!r.ok) { ElMessage.error(r.message || '下载失败'); return }
    triggerBrowserDownload(r.blob, r.filename)
    ElMessage.success(`已下载「${r.filename}」`)
  })
}
function ctxRename() {
  if (!ctxMenu.target) return
  closeContextMenu()
  selected.value = ctxMenu.target
  openRename()
}
function ctxMove() {
  if (!ctxMenu.target) return
  closeContextMenu()
  selected.value = ctxMenu.target
  openMove()
}
function ctxDelete() {
  if (!ctxMenu.target) return
  closeContextMenu()
  selected.value = ctxMenu.target
  onDelete()
}
function ctxOpen() {
  if (!ctxMenu.target) return
  closeContextMenu()
  selected.value = ctxMenu.target
}
function ctxRefreshSubtree() {
  closeContextMenu()
  loadTree()
}

// === 弹窗状态 ===
const dialogs = reactive({
  createFolder: false,
  createFile: false,
  rename: false,
  move: false,
  upload: false,
})
const dialogCtx = reactive({
  parentPath: '',
  path: '',
  oldName: '',
  isFile: false,
  isDir: false,
})

async function onCreated(item) { await loadTree() }
async function onUploaded() { await loadTree() }
async function onRenamed(item) {
  // 重命名后：刷新树 + 如果是当前选中项，跳转到新路径
  await loadTree()
  if (selected.value) {
    // 简单做法：选中清掉，用户重新点
    selected.value = null
    fileMeta.value = { name: '', path: '', size: 0, modifiedAt: 0, extension: '', isText: true, content: '', encoding: '' }
  }
}
async function onMoved(item) { await loadTree(); selected.value = null }

// === 项目切换监听 ===
watch(
  () => currentStore.currentProject,
  async (newProj, oldProj) => {
    // 项目从无到有时也要刷新
    const oldId = oldProj?.id
    const newId = newProj?.id
    if (oldId === newId) return
    selected.value = null
    fileMeta.value = { name: '', path: '', size: 0, modifiedAt: 0, extension: '', isText: true, content: '', encoding: '' }
    fileError.value = ''
    keyword.value = ''
    if (newProj) await refreshAll()
    else { treeData.value = [] }
  },
  { immediate: true }  // 项目对象已存在时也立即拉树（处理初始 mount 时机问题）
)

function onProjectChanged() {
  selected.value = null
  fileMeta.value = { name: '', path: '', size: 0, modifiedAt: 0, extension: '', isText: true, content: '', encoding: '' }
  fileError.value = ''
  keyword.value = ''
  refreshAll()
}
window.addEventListener('aiqe:project-switched', onProjectChanged)
window.addEventListener('aiqe:current-project-changed', onProjectChanged)
</script>

<style scoped>
.workspace-page {
  display: flex; flex-direction: column;
  padding: 12px 16px 16px;
  box-sizing: border-box;
  height: calc(100vh - 56px - 40px);
  position: relative;
}
.page-header {
  display: flex; align-items: center; justify-content: space-between;
  /* 高度、字号、边距已由全局 .page-header 统一管理 */
}
.page-header h1 {
  /* 全局已设置 font-size/font-weight/margin */
}
.header-meta {
  display: flex; align-items: center; gap: 8px;
  font-size: 13px; color: var(--color-text-3);
}
.header-meta .project-name { color: var(--color-text); font-weight: 500; }
.header-meta .project-name.empty { color: var(--color-text-3); font-style: italic; }

.empty { padding: 60px 0; text-align: center; }
.content { flex: 1; display: flex; flex-direction: column; min-height: 0; }

/* 项目信息卡 / 信息行 已移除（按用户要求：去掉工作空间路径 / 节点数 / 默认根目录 三张统计卡） */

/* 文件树卡 */
.tree-card {
  flex: 1; min-height: 0;
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  padding: 18px 22px;
  display: flex; flex-direction: column;
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}
.tree-header {
  display: flex; align-items: center; gap: 8px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--color-border);
  margin-bottom: 14px;
  color: var(--color-primary);
  flex-wrap: wrap;
}
.tree-title { font-size: 15px; font-weight: 600; color: var(--color-text); }
.tree-meta { font-size: 12px; color: var(--color-text-3); font-weight: 400; display: flex; align-items: center; gap: 4px; }
.tree-meta .warn-icon { color: var(--color-warning, #e6a23c); }
.tree-tools {
  margin-left: auto;
  display: flex; align-items: center; gap: 8px;
}
.search-input { width: 200px; }

.tree-body { flex: 1; display: flex; min-height: 0; gap: 16px; }

.tree-pane {
  width: 30%;
  min-width: 240px;
  max-width: 420px;
  border-right: 1px solid var(--color-border);
  overflow: auto;
  padding: 4px 4px 4px 0;
}
.tree-pane::-webkit-scrollbar { width: 6px; }
.tree-pane::-webkit-scrollbar-thumb { background: rgba(0, 212, 255, 0.2); border-radius: 3px; }
.tree-pane.is-drop-target {
  position: relative;
  border: 2px dashed var(--color-primary);
  border-radius: var(--radius-sm);
  background: rgba(0, 212, 255, 0.04);
}
.tree-pane.is-drop-target::after {
  content: '松开鼠标上传到 ' attr(data-target-path);
  position: absolute;
  top: 50%; left: 50%;
  transform: translate(-50%, -50%);
  background: rgba(0, 212, 255, 0.95);
  color: #020617;
  padding: 8px 16px;
  border-radius: var(--radius);
  font-size: 13px;
  font-weight: 600;
  pointer-events: none;
  z-index: 10;
  box-shadow: 0 4px 12px rgba(0, 212, 255, 0.3);
}
.tree-pane.is-drop-active { border-color: var(--color-accent, #10b981); }

/* 文件树折叠/展开手柄：位于树与预览区之间 */
.tree-collapse-handle {
  flex-shrink: 0;
  align-self: center;
  width: 18px;
  height: 64px;
  padding: 0;
  border: 1px solid var(--color-border);
  border-radius: 9px;
  background: var(--bg-surface-2, rgba(255, 255, 255, 0.06));
  color: var(--color-text-3);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: color 0.15s, border-color 0.15s;
}
.tree-collapse-handle:hover {
  color: var(--color-primary) !important;
  -webkit-text-fill-color: var(--color-primary) !important;
  border-color: var(--color-primary);
}

:deep(.file-tree) { background: transparent !important; }
:deep(.file-tree .el-tree-node__content) { height: 30px; border-radius: var(--radius-sm); }
:deep(.file-tree .el-tree-node__content:hover) { background: rgba(0, 212, 255, 0.06); }
:deep(.file-tree .el-tree-node.is-current > .el-tree-node__content) {
  background: rgba(0, 212, 255, 0.15) !important;
  color: var(--color-primary) !important;
}
.tree-row { display: inline-flex; align-items: center; gap: 6px; width: 100%; min-width: 0; }
.tree-row.is-preset .row-name { color: var(--color-primary); font-weight: 500; }
.row-icon.dir { color: var(--color-primary); }
.row-icon.file { color: var(--color-text-3); }
.row-name {
  flex: 1; min-width: 0;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  font-size: 13px;
}
.row-tag { font-size: 10px !important; padding: 0 4px !important; }

.preview-pane {
  flex: 1; min-width: 0;
  display: flex; flex-direction: column;
  overflow: hidden;
  padding: 0 4px;
  min-height: 0;
}
.placeholder {
  flex: 1;
  display: flex; flex-direction: column;
  align-items: center; justify-content: center;
  color: var(--color-text-3);
  gap: 16px;
}
.placeholder-icon { font-size: 56px; opacity: 0.4; }
.placeholder-text { margin: 0; font-size: 13px; }

.detail-title {
  display: flex; align-items: center; gap: 8px;
  margin: 0 0 14px;
  font-size: 16px; font-weight: 600;
  color: var(--color-text);
}
.detail-title .el-icon { color: var(--color-primary); }

.file-toolbar {
  display: flex; justify-content: space-between; align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.file-toolbar .detail-title { margin: 0; }
.file-actions { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }

.dir-detail {
  flex: 1; min-height: 0;
  overflow: auto;
}

.file-detail {
  flex: 1; min-height: 0;
  display: flex; flex-direction: column;
  overflow: hidden;
}
.file-body {
  flex: 1; min-height: 0;
  overflow: auto;
  display: flex; flex-direction: column;
  gap: 12px;
}
.file-meta { margin-bottom: 4px; }
.file-viewer {
  flex: 1; min-height: 0;
  display: flex; flex-direction: column;
}
.file-viewer-nested {
  min-height: 320px;
}
.text-preview {
  margin-top: 8px;
  padding: 14px;
  background: rgba(2, 6, 23, 0.5);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  max-height: 600px;
  overflow: auto;
}
html[data-theme="light"] .text-preview {
  background: rgba(255, 255, 255, 0.85);
}
.text-preview pre {
  margin: 0;
  white-space: pre-wrap; word-break: break-all;
  font-size: 12px; line-height: 1.6;
  color: var(--color-text-2);
}
.file-error { margin-top: 12px; }
.binary-preview { margin-top: 12px; }
.mono { font-family: var(--font-mono); }

/* 右键菜单 */
.ctx-menu {
  position: fixed;
  list-style: none; margin: 0; padding: 6px 0;
  background: var(--bg-surface, #0f172a);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
  z-index: 9999;
  min-width: 180px;
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}
.ctx-item {
  display: flex; align-items: center; gap: 8px;
  padding: 8px 14px;
  font-size: 13px; color: var(--color-text);
  cursor: pointer;
  transition: var(--transition);
}
.ctx-item:hover { background: rgba(0, 212, 255, 0.12); color: var(--color-primary); }
.ctx-item.disabled { opacity: 0.4; cursor: not-allowed; pointer-events: none; }
.ctx-item.danger { color: var(--color-danger, #f43f5e); }
.ctx-item.danger:hover { background: rgba(244, 63, 94, 0.12); }
.ctx-divider {
  height: 1px; margin: 4px 6px;
  background: var(--color-border);
}
</style>