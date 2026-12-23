<template>
  <div class="special-view">
    <div class="sv-toolbar">
      <span class="toolbar-info">
        <el-icon><MagicStick /></el-icon>
        <span>专属视图 · {{ typeLabel }}</span>
        <el-tag size="small" effect="plain" type="warning">convert: {{ convert }}</el-tag>
      </span>
      <div class="toolbar-actions">
        <slot name="actions" />
      </div>
    </div>
    <div class="sv-body">
      <el-alert
        :title="`${typeLabel} 专属渲染待下个迭代实现`"
        type="info"
        :closable="false"
        show-icon
        class="sv-alert"
      >
        <template #default>
          <p>本轮已识别 frontmatter 中的 <code>convert: {{ convert }}</code>，并自动跳转至此专属视图。</p>
          <p class="sub">当前先展示 <strong>分屏编辑模式</strong>用于调试；下轮将按渲染规范-AIQE 平台·文档生成提示词.md 实现：</p>
          <ul class="hint-list">
            <li v-if="convert === 'apidoc'">接口文档：左侧可编辑表单（基本信息 / URL 参数 / 请求头 / 请求体 / 响应），右侧在线调试面板</li>
            <li v-if="convert === 'apitest'">接口用例：左侧用例标题列表（编号 + 标题），右侧展开详情</li>
            <li v-if="convert === 'uitest'">UI 用例：左侧用例标题列表，右侧展开（用例信息 / 测试步骤 / 预期结果）</li>
            <li v-if="convert === 'mindmap'">测试点思维导图：按大纲解析为脑图节点</li>
          </ul>
        </template>
      </el-alert>

      <!-- 占位：直接复用 MarkdownEditor，方便用户编辑源码并保存 -->
      <slot name="editor" />
    </div>
  </div>
</template>

<script setup>
import { computed, defineProps } from 'vue'
import { MagicStick } from '@element-plus/icons-vue'

const props = defineProps({
  path: { type: String, required: true },
  convert: { type: String, default: '' },
})

const typeLabel = computed(() => {
  const map = {
    apidoc: '接口文档',
    apitest: '接口用例',
    uitest: 'UI 用例',
    mindmap: '测试点思维导图',
  }
  return map[props.convert] || props.convert
})
</script>

<style scoped>
.special-view {
  display: flex; flex-direction: column;
  height: 100%; min-height: 0;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
  overflow: hidden;
  background: var(--bg-surface);
}
.sv-toolbar {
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
.sv-body {
  flex: 1; min-height: 0;
  padding: 16px;
  overflow: auto;
  display: flex; flex-direction: column;
  gap: 12px;
}
.sv-alert { flex-shrink: 0; }
.hint-list {
  margin: 8px 0 0;
  padding-left: 20px;
  color: var(--color-text-2);
  font-size: 13px;
  line-height: 1.8;
}
.sub { margin-top: 8px; color: var(--color-text-2); font-size: 13px; }
.sv-alert :deep(code) {
  font-family: var(--font-mono);
  background: rgba(0, 212, 255, 0.08);
  padding: 1px 5px;
  border-radius: 3px;
  color: var(--color-primary);
}
</style>