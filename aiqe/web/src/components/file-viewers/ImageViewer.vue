<template>
  <div class="image-viewer">
    <div class="iv-toolbar">
      <span class="toolbar-info">
        <el-icon><Picture /></el-icon>
        图片预览 · {{ meta.name }} · {{ formatSize(meta.size) }}
      </span>
      <div class="toolbar-actions">
        <el-button-group>
          <el-button size="small" @click="zoom = Math.max(0.2, zoom - 0.2)">-</el-button>
          <el-button size="small" @click="zoom = 1">{{ Math.round(zoom * 100) }}%</el-button>
          <el-button size="small" @click="zoom = Math.min(5, zoom + 0.2)">+</el-button>
        </el-button-group>
        <el-button size="small" @click="rotate = (rotate + 90) % 360">旋转</el-button>
      </div>
    </div>
    <div class="iv-body">
      <img
        v-if="src"
        :src="src"
        :style="{ transform: `scale(${zoom}) rotate(${rotate}deg)` }"
        class="iv-img"
        :alt="meta.name"
      />
      <el-empty v-else description="无法预览" />
    </div>
  </div>
</template>

<script setup>
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { Picture } from '@element-plus/icons-vue'
import { http } from '../../api/http.js'
const props = defineProps({
  path: { type: String, required: true },
  projectId: { type: String, required: true },
  meta: { type: Object, default: () => ({ name: '', size: 0 }) },
})

const src = ref('')
const zoom = ref(1)
const rotate = ref(0)

function formatSize(b) {
  if (!b) return '0 B'
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  return `${(b / 1024 / 1024).toFixed(2)} MB`
}

// 直接走 /raw 取二进制原字节（带 token），用 objectURL 预览。
// 不再用 /file 的 base64：录制截图常超过 256KB 的文本预览上限，会被后端拒绝；
// 也不能用 /download：那个接口单文件也会打成 zip（下载语义）。
async function loadImage() {
  try {
    const r = await http.get(`/workspaces/${props.projectId}/raw`, {
      query: { path: props.path },
      responseType: 'blob',
    })
    if (r.ok && r.data instanceof Blob) {
      if (src.value && src.value.startsWith('blob:')) URL.revokeObjectURL(src.value)
      src.value = URL.createObjectURL(r.data)
    } else {
      src.value = ''
    }
  } catch {
    src.value = ''
  }
}

onMounted(loadImage)
// 组件没有 :key，切换到另一张图片时 props 变但不会重新挂载，这里手动重载
watch(() => props.path, loadImage)
onBeforeUnmount(() => {
  if (src.value && src.value.startsWith('blob:')) URL.revokeObjectURL(src.value)
})
</script>

<style scoped>
.image-viewer {
  display: flex; flex-direction: column;
  height: 100%; min-height: 0;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
  overflow: hidden;
  background: var(--bg-surface);
}
.iv-toolbar {
  display: flex; align-items: center; justify-content: space-between;
  padding: 8px 12px;
  border-bottom: 1px solid var(--color-border);
  background: rgba(2, 6, 23, 0.5);
  flex-shrink: 0;
  gap: 8px;
}
.toolbar-info {
  display: flex; align-items: center; gap: 6px;
  font-size: 12px; color: var(--color-text-3);
}
.iv-body {
  flex: 1; min-height: 0;
  overflow: auto;
  display: flex; align-items: center; justify-content: center;
  background: rgba(2, 6, 23, 0.4);
  padding: 16px;
}
.iv-img {
  max-width: 100%; max-height: 100%;
  transition: transform 200ms ease;
  transform-origin: center center;
}
</style>