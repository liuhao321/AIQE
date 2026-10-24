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
import { ref, onMounted, onBeforeUnmount, defineProps } from 'vue'
import { Picture } from '@element-plus/icons-vue'
import { http } from '../../api/http.js'
import { getToken } from '../../api/http.js'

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

// 直接拿一个带 token 的 dataURL 来预览（避免跨域/认证问题）
async function loadImage() {
  const token = getToken()
  // 优先走我们的 readFile（图片会返回 base64 + encoding=base64）
  const r = await http.get(`/workspaces/${props.projectId}/file`, {
    query: { path: props.path }
  })
  if (r.ok && r.data.isText === false && r.data.encoding === 'base64') {
    src.value = `data:image/${extOf(props.meta.name)};base64,${r.data.content}`
  } else {
    src.value = ''
  }
}

function extOf(name) {
  const i = name.lastIndexOf('.')
  if (i < 0) return 'png'
  return name.substring(i + 1).toLowerCase()
}

onMounted(loadImage)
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