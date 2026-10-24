<template>
  <div class="html-viewer">
    <div class="hv-toolbar">
      <span class="toolbar-info">
        <el-icon><Document /></el-icon>
        HTML 预览 · {{ meta.name }}
      </span>
      <div class="toolbar-actions">
        <el-button-group>
          <el-button size="small" :type="mode === 'preview' ? 'primary' : ''" @click="mode = 'preview'">
            预览
          </el-button>
          <el-button size="small" :type="mode === 'source' ? 'primary' : ''" @click="mode = 'source'">
            源码
          </el-button>
        </el-button-group>
      </div>
    </div>
    <div class="hv-body">
      <iframe
        v-if="mode === 'preview' && srcDoc"
        :srcdoc="srcDoc"
        class="hv-iframe"
        sandbox="allow-same-origin"
        referrerpolicy="no-referrer"
      ></iframe>
      <pre v-else-if="mode === 'source'" class="hv-source"><code>{{ content }}</code></pre>
      <el-empty v-else description="无法预览" />
    </div>
  </div>
</template>

<script setup>
import { ref, computed, defineProps } from 'vue'
import { Document } from '@element-plus/icons-vue'

const props = defineProps({
  path: { type: String, required: true },
  content: { type: String, default: '' },
  meta: { type: Object, default: () => ({ name: '' }) },
})

const mode = ref('preview')

// 通过 srcdoc 直接渲染，相对路径资源没法直接 load（浏览器安全）
// 用 document-base 让 <a>/<img> 等相对路径走空白 base
const srcDoc = computed(() => {
  if (!props.content) return ''
  // 尝试注入 <base> 让资源解析指向 about:blank（无法跨文件，但能正常渲染内部样式/脚本）
  // 真实开发场景：建议前端把整个 HTML 资源统一用相对路径，配合静态文件服务
  if (/<head[^>]*>/i.test(props.content)) {
    return props.content.replace(/<head([^>]*)>/i, (m, attrs) => {
      // 避免重复插入
      if (/<base\b/i.test(props.content)) return m
      return `<head${attrs}><base href="about:blank">`
    })
  }
  return `<base href="about:blank">${props.content}`
})
</script>

<style scoped>
.html-viewer {
  display: flex; flex-direction: column;
  height: 100%; min-height: 0;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
  overflow: hidden;
  background: #ffffff;  /* HTML 预览给白底，对比正常 */
}
.hv-toolbar {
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
.hv-body {
  flex: 1; min-height: 0;
  display: flex;
}
.hv-iframe {
  flex: 1; min-height: 0;
  border: none;
  background: #ffffff;
  width: 100%; height: 100%;
}
.hv-source {
  flex: 1; min-height: 0;
  margin: 0;
  padding: 14px;
  background: #0f172a;
  color: var(--color-text);
  font-family: var(--font-mono);
  font-size: 12.5px; line-height: 1.6;
  overflow: auto;
  white-space: pre;
}
</style>