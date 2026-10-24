<template>
  <div class="mindmap-view" :class="{ 'is-light': isLight }">
    <!-- 顶部工具栏 -->
    <div class="mm-toolbar">
      <span class="toolbar-info">
        <el-icon><Share /></el-icon>
        <span>思维导图</span>
        <el-tag size="small" effect="plain" type="warning">convert: mindmap</el-tag>
        <span class="stat">节点 {{ totalCount }} 个</span>
      </span>
      <div class="toolbar-actions">
        <el-select v-model="currentLayout" size="small" class="layout-select" @change="onChangeLayout">
          <el-option label="逻辑结构图" value="logicalStructure" />
          <el-option label="思维导图" value="mindMap" />
          <el-option label="组织结构图" value="organizationStructure" />
          <el-option label="目录组织图" value="directoryTree" />
          <el-option label="时间轴" value="timeline" />
          <el-option label="鱼骨图" value="fishbone" />
        </el-select>
        <el-button-group>
          <el-button size="small" :icon="ZoomOut" @click="zoomOut" title="缩小" />
          <el-button size="small" @click="resetZoom">{{ Math.round(zoom * 100) }}%</el-button>
          <el-button size="small" :icon="ZoomIn" @click="zoomIn" title="放大" />
          <el-button size="small" :icon="FullScreen" @click="fitView" title="适应屏幕" />
        </el-button-group>
        <el-divider direction="vertical" />
        <el-button
          size="small"
          :type="readonly ? 'primary' : 'warning'"
          @click="toggleReadonly"
        >{{ readonly ? '编辑' : '完成编辑' }}</el-button>
        <el-button
          type="primary"
          size="small"
          :icon="Check"
          :loading="saving"
          :disabled="readonly || !isDirty"
          @click="onSave"
        >保存</el-button>
      </div>
    </div>

    <!-- 画布容器：simple-mind-map 自行渲染 -->
    <div ref="mindmapRef" class="mm-container" v-loading="isLoading"></div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { Share, ZoomIn, ZoomOut, FullScreen, Check } from '@element-plus/icons-vue'
import { useThemeStore } from '../../stores/theme.js'
import MindMap from 'simple-mind-map'
import { transformMarkdownTo } from 'simple-mind-map/src/parse/markdownTo.js'
import { transformToMarkdown } from 'simple-mind-map/src/parse/toMarkdown.js'

const props = defineProps({
  path: { type: String, required: true },
  content: { type: String, default: '' },
})

const emit = defineEmits(['save'])

const theme = useThemeStore()
const isLight = computed(() => theme.mode === 'light')

/* ============================================================
 * 状态
 * ============================================================ */
const mindmapRef = ref(null)
const mindMapInstance = ref(null)
const zoom = ref(1)
const readonly = ref(true)
const saving = ref(false)
const isDirty = ref(false)
const isLoading = ref(false)
const currentLayout = ref('logicalStructure')
const totalCount = ref(0)

let resizeObserver = null
let loadingFallbackTimer = null

/* ============================================================
 * Markdown ↔ 脑图数据
 * ============================================================ */
function stripFrontmatter(content) {
  return String(content || '').replace(/^\uFEFF?\s*---\r?\n[\s\S]*?\r?\n---\r?\n?/, '')
}

function frontmatterText() {
  const m = String(props.content || '').match(/^\uFEFF?\s*---\r?\n[\s\S]*?\r?\n---\r?\n?/)
  return m ? m[0].trimEnd() : '---\nconvert: mindmap\n---'
}

/** 脑图节点数统计 */
function countNodes(node) {
  if (!node) return 0
  let n = 1
  for (const c of node.children || []) n += countNodes(c)
  return n
}

/* ============================================================
 * 初始化
 * ============================================================ */
function initMindMap() {
  if (!mindmapRef.value || mindMapInstance.value) return
  const data = transformMarkdownTo(stripFrontmatter(props.content))
  totalCount.value = countNodes(data)
  isLoading.value = true

  mindMapInstance.value = new MindMap({
    el: mindmapRef.value,
    data,
    layout: currentLayout.value,
    theme: isLight.value ? 'default' : 'dark',
    scaleInterval: 10,
    minScale: 0.2,
    maxScale: 3,
    mousewheelAction: 'zoom',
    mousewheelZoomActionReverse: false,
    isReadOnly: readonly.value,
    fit: true,
    exportPadding: 20,
  })

  mindMapInstance.value.on('scale', (s) => { zoom.value = s })
  mindMapInstance.value.on('data_change', () => {
    isDirty.value = true
    totalCount.value = countNodes(mindMapInstance.value.getData())
  })
  mindMapInstance.value.on('view_data_change', () => {
    zoom.value = mindMapInstance.value?.view?.scale || 1
  })
  const onFirstRenderEnd = () => {
    isLoading.value = false
    clearTimeout(loadingFallbackTimer)
    mindMapInstance.value?.off('node_tree_render_end', onFirstRenderEnd)
  }
  mindMapInstance.value.on('node_tree_render_end', onFirstRenderEnd)
  // 兜底：渲染事件不触发时最多等 8 秒
  loadingFallbackTimer = setTimeout(() => {
    isLoading.value = false
    mindMapInstance.value?.off('node_tree_render_end', onFirstRenderEnd)
  }, 8000)

  // 容器尺寸变化时自适应重排
  resizeObserver = new ResizeObserver(() => {
    mindMapInstance.value?.resize?.()
  })
  resizeObserver.observe(mindmapRef.value)
}

/* ============================================================
 * 工具栏动作
 * ============================================================ */
function zoomIn() { mindMapInstance.value?.view?.enlarge?.() }
function zoomOut() { mindMapInstance.value?.view?.narrow?.() }
function resetZoom() { mindMapInstance.value?.view?.setScale?.(1) }
function fitView() { mindMapInstance.value?.view?.fit?.() }

function toggleReadonly() {
  readonly.value = !readonly.value
  mindMapInstance.value?.setReadOnly?.(readonly.value)
  if (readonly.value) isDirty.value = isDirty.value // 状态保留，等保存
}

function onChangeLayout() {
  mindMapInstance.value?.setLayout?.(currentLayout.value)
}

/* ============================================================
 * 保存：脑图数据 → Markdown（保留 frontmatter）
 * ============================================================ */
async function onSave() {
  if (!isDirty.value || !mindMapInstance.value) return
  saving.value = true
  try {
    const data = mindMapInstance.value.getData()
    const md = transformToMarkdown(data)
    const finalContent = `${frontmatterText()}\n\n${md.trim()}\n`
    await emit('save', { path: props.path, content: finalContent })
    ElMessage.success('已保存到磁盘')
    isDirty.value = false
  } catch (e) {
    ElMessage.error('保存失败：' + (e?.message || ''))
  } finally {
    saving.value = false
  }
}

/* ============================================================
 * 内容同步 & 生命周期
 * ============================================================ */
let lastContent = ''
function reloadFromContent() {
  if (!mindMapInstance.value) return
  const data = transformMarkdownTo(stripFrontmatter(props.content))
  totalCount.value = countNodes(data)
  mindMapInstance.value.setData(data)
  mindMapInstance.value.render()
  mindMapInstance.value.view?.fit?.()
  isDirty.value = false
}

onMounted(async () => {
  lastContent = props.content
  await nextTick()
  initMindMap()
})
onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  clearTimeout(loadingFallbackTimer)
  mindMapInstance.value?.destroy?.()
  mindMapInstance.value = null
})

watch(() => props.content, (v) => {
  if (v === lastContent) return
  lastContent = v
  reloadFromContent()
})
watch(isLight, () => {
  mindMapInstance.value?.setTheme?.(isLight.value ? 'default' : 'dark')
})
</script>

<style scoped>
.mindmap-view {
  display: flex; flex-direction: column;
  height: 100%; min-height: 0;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
  overflow: hidden;
  background: var(--bg-surface);
  position: relative;
}
.mm-toolbar {
  display: flex; align-items: center; justify-content: space-between;
  padding: 8px 14px;
  border-bottom: 1px solid var(--color-border);
  background: rgba(2, 6, 23, 0.5);
  flex-shrink: 0;
  flex-wrap: wrap;
  gap: 8px;
  z-index: 2;
}
.mindmap-view.is-light .mm-toolbar { background: rgba(248, 250, 252, 0.8); }
.toolbar-info { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--color-text-3); flex: 1; }
.toolbar-info .el-icon { color: var(--color-primary); }
.stat { color: var(--color-text-3); font-size: 12px; margin-left: 4px; }
.toolbar-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.layout-select { width: 128px; }

/* simple-mind-map 画布容器：需要显式尺寸 */
.mm-container {
  flex: 1; min-height: 0;
  position: relative;
  overflow: hidden;
}
.mm-container :deep(.smm-container) {
  width: 100%; height: 100%;
}
</style>
