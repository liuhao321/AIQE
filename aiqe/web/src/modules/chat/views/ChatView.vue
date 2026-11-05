<!--
  views/ChatView.vue — AI 对话整页（/workspace/chat）

  和右侧面板共用同一段对话（stores/chat.js），
  适合需要大画布的场景（看长代码 / 报告）。
-->
<template>
  <div class="chat-page">
    <ChatBody :rows="3" />
  </div>
</template>

<script setup>
import ChatBody from '../components/ChatBody.vue'
</script>

<style scoped>
.chat-page {
  /* 高度由布局层的 .tab-page-view（flex）分配，这里撑满并纵向排列 */
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  padding: 12px 16px;
}
</style>
