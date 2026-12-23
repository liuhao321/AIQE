<!--
  components/ChatPanel.vue — 右侧停靠的 AI 对话面板

  - 挤压式：面板占右侧固定宽度，主内容区自动变窄（不遮挡内容）
  - 默认收起；收起后右侧留一条竖标签，点它再展开
-->
<template>
  <aside class="chat-panel" :class="{ 'is-collapsed': !chat.panelOpen }">
    <!-- 展开态：完整的对话主体 -->
    <div v-if="chat.panelOpen" class="chat-panel-inner">
      <ChatBody :rows="3" show-collapse />
    </div>

    <!-- 收起态：右侧留一条竖标签 -->
    <button v-else class="chat-panel-tab" title="展开 AI 对话" @click="chat.togglePanel()">
      <el-icon><ChatDotRound /></el-icon>
      <span class="chat-panel-tab-text">AI 对话</span>
    </button>
  </aside>
</template>

<script setup>
import { ChatDotRound } from '@element-plus/icons-vue'

import { useChatStore } from '../../../stores/chat.js'
import ChatBody from './ChatBody.vue'

const chat = useChatStore()
</script>

<style scoped>
.chat-panel {
  flex: none;
  width: min(420px, 100vw);
  min-width: 0;
  display: flex;
  flex-direction: column;
  border-left: 1px solid var(--color-border);
  transition: width var(--transition);
}

.chat-panel-inner {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

/* 收起态：只剩一条窄标签 */
.chat-panel.is-collapsed {
  width: 40px;
}

.chat-panel-tab {
  height: 100%;
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding-top: 14px;
  background: var(--bg-surface);
  backdrop-filter: blur(12px);
  color: var(--color-text-3);
  cursor: pointer;
  transition: color var(--transition), background var(--transition);
}

.chat-panel-tab:hover {
  color: var(--color-primary);
  background: var(--bg-hover);
}

.chat-panel-tab .el-icon {
  font-size: 18px;
}

.chat-panel-tab-text {
  writing-mode: vertical-rl;
  letter-spacing: 2px;
  font-size: 12px;
}

/* 浅色主题 */
html[data-theme='light'] .chat-panel {
  border-left-color: rgba(15, 30, 60, 0.12);
}
html[data-theme='light'] .chat-panel-tab {
  background: rgba(255, 255, 255, 0.92);
}
@media (max-width: 1080px) {
  .chat-panel:not(.is-collapsed) {
    position: absolute; inset: 56px 0 0 auto; z-index: 9;
    background: var(--bg-base); box-shadow: var(--shadow-lg);
  }
}
@media (max-width: 720px) {
  .chat-panel.is-collapsed { display: none; }
}
</style>
