<template>
  <div class="glass-card ws-header">
    <div class="header-main">
      <h1 class="header-title">{{ title }}</h1>
      <!-- 用 div 而不是 p：插槽里可能放 flex 结构的说明块（div 不能塞进 p） -->
      <div v-if="desc || $slots.desc" class="header-desc">
        <slot name="desc">{{ desc }}</slot>
      </div>
    </div>
    <!-- 右上角：自定义内容 + 工作空间存储路径 -->
    <div v-if="$slots.extra || path" class="header-right">
      <slot name="extra" />
      <div v-if="path" class="path-box" :title="path">
        <el-icon><FolderOpened /></el-icon>
        <code class="mono">{{ path }}</code>
      </div>
    </div>
  </div>
</template>

<script setup>
import { FolderOpened } from '@element-plus/icons-vue'

defineProps({
  /** 标题，如「MCP 中心」 */
  title: { type: String, default: '' },
  /** 说明文字（纯文本用这个；需要富文本用 #desc 插槽） */
  desc: { type: String, default: '' },
  /** 右上角展示的工作空间路径（留空则不显示路径框） */
  path: { type: String, default: '' }
})
</script>

<style scoped>
.ws-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 18px 20px;
  margin-bottom: 16px;
}
.header-main { min-width: 0; }
.header-title {
  font-size: 17px;
  font-weight: 600;
  color: var(--color-text);
  display: flex;
  align-items: center;
  gap: 10px;
  line-height: 1.2;
}
/* 标题前的竖条（呼应全局 .page-header 的科技风装饰） */
.header-title::before {
  content: '';
  width: 4px;
  height: 16px;
  border-radius: 2px;
  background: linear-gradient(180deg, var(--color-primary), var(--color-secondary));
  box-shadow: 0 0 8px var(--glow-primary);
}
.header-desc {
  font-size: 13px;
  color: var(--color-text-3);
  margin-top: 8px;
  line-height: 1.6;
}
/* 说明里的行内代码（插槽内容属于父组件作用域，必须用 :deep） */
.header-desc :deep(code) {
  background: var(--bg-surface-2);
  border: 1px solid var(--color-border);
  border-radius: 4px;
  padding: 1px 6px;
  color: var(--color-danger);
  font-size: 12px;
}

/* 右上角区域：自定义内容 + 路径框 */
.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
}

/* 存储路径（右上角） */
.path-box {
  display: flex;
  align-items: center;
  gap: 8px;
  max-width: 46%;
  padding: 8px 14px;
  border-radius: 10px;
  background: var(--bg-surface-2);
  border: 1px solid var(--color-border);
  font-size: 12.5px;
  color: var(--color-text-3);
}
.path-box .el-icon { font-size: 15px; flex-shrink: 0; }
.path-box code {
  color: var(--color-text-2);
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 浅色主题：路径框用淡灰底，和白卡片区分开 */
html[data-theme="light"] .path-box {
  background: rgba(15, 30, 60, 0.04);
  border-color: rgba(15, 30, 60, 0.08);
}
</style>
