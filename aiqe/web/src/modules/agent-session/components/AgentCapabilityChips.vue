<!--
  components/AgentCapabilityChips.vue — 当前智能体绑定的能力（输入框区域）

  只读展示：绑定的 MCP 名称列表（绑定的 Skill 不再展示，输入 / 时可在技能面板里看）。
  切换智能体时随之刷新（数据来自智能体中心那条配置）。

  v2：**默认折叠成一行小胶囊**，点开才用浮层展开 —— 输入框区域不再被它占掉。
-->
<template>
  <div v-if="agent" class="cap-chips">
    <button class="cap-trigger" type="button" @click="open = !open">
      <el-icon><Connection /></el-icon>
      <span>MCP</span>
      <span v-if="mcps.length" class="cap-count">{{ mcps.length }}</span>
      <el-icon class="cap-arrow"><ArrowDown /></el-icon>
    </button>

    <div v-if="open" class="cap-pop">
      <div class="cap-pop-title">当前智能体绑定的 MCP</div>
      <el-tag
        v-for="m in mcps"
        :key="`mcp-${m}`"
        size="small"
        type="warning"
        effect="plain"
        class="cap-chip"
      >
        MCP · {{ m }}
      </el-tag>
      <div v-if="!mcps.length" class="cap-empty">未绑定 MCP</div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ArrowDown, Connection } from '@element-plus/icons-vue'

import { useChatStore } from '../../../stores/chat.js'

const chat = useChatStore()
const open = ref(false)

/** 当前选中的智能体 */
const agent = computed(() => chat.currentAgent())

const mcps = computed(() => agent.value?.mcp || [])
</script>

<style scoped>
.cap-chips {
  position: relative;
  display: inline-flex;
  margin-bottom: 6px;
}

.cap-trigger {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  font-size: 11px;
  color: var(--el-text-color-primary);
  background: transparent;
  border: 1px solid var(--el-border-color);
  border-radius: 12px;
  cursor: pointer;
}
.cap-trigger:hover {
  border-color: var(--el-color-primary);
}
.cap-count {
  min-width: 14px;
  padding: 0 4px;
  border-radius: 7px;
  background: var(--el-color-primary);
  color: #fff;
  font-size: 10px;
  line-height: 14px;
  text-align: center;
}
.cap-arrow {
  font-size: 10px;
  opacity: 0.6;
}

/* 浮层：向上弹出，不占聊天区 */
.cap-pop {
  position: absolute;
  bottom: calc(100% + 6px);
  left: 0;
  z-index: 20;
  min-width: 220px;
  padding: 10px 12px;
  background: var(--el-bg-color-overlay);
  border: 1px solid var(--el-border-color);
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.16);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.cap-pop-title {
  width: 100%;
  font-size: 11px;
  color: var(--el-text-color-primary);
  opacity: 0.7;
}
.cap-chip {
  max-width: 240px;
}
.cap-empty {
  font-size: 12px;
  color: var(--el-text-color-primary);
  opacity: 0.7;
}
</style>