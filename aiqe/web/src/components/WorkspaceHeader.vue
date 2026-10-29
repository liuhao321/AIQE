<!--
  components/WorkspaceHeader.vue — 页头说明行

  原来是「大标题 + 说明 + 右上角路径」的 glass-card 卡片页头，
  现在只保留一行说明文字（desc / #desc 插槽）。
  title / path 仍声明为 props：老页面传了不会落到 DOM 上。
-->
<template>
  <div v-if="desc || $slots.desc" class="ws-header-desc">
    <!-- 用 div 而不是 p：插槽里可能放 flex 结构的说明块（div 不能塞进 p） -->
    <slot name="desc">{{ desc }}</slot>
  </div>
</template>

<script setup>
defineProps({
  /** 标题（已不再展示，仅为兼容老页面传参保留） */
  title: { type: String, default: '' },
  /** 说明文字（纯文本用这个；需要富文本用 #desc 插槽） */
  desc: { type: String, default: '' },
  /** 工作空间路径（已不再展示，仅为兼容老页面传参保留） */
  path: { type: String, default: '' }
})
</script>

<style scoped>
.ws-header-desc {
  padding: 2px 20px 12px;
  font-size: 13px;
  color: var(--color-text-3);
  line-height: 1.6;
}

/* 说明里的行内代码（插槽内容属于父组件作用域，必须用 :deep） */
.ws-header-desc :deep(code) {
  background: var(--bg-surface-2);
  border: 1px solid var(--color-border);
  border-radius: 4px;
  padding: 1px 6px;
  color: var(--color-danger);
  font-size: 12px;
}
</style>
