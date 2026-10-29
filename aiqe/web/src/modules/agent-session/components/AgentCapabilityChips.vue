<!--
  components/AgentCapabilityChips.vue — 当前智能体绑定的能力（输入框区域）

  只读展示：绑定的 MCP 名称列表（绑定的 Skill 不再展示，输入 / 时可在技能面板里看）。
  切换智能体时随之刷新（数据来自智能体中心那条配置）。
-->
<template>
  <div v-if="agent" class="cap-chips">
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
    <span v-if="!mcps.length" class="cap-empty">
      该智能体没有绑定 MCP
    </span>
  </div>
</template>

<script setup>
import { computed } from 'vue'

import { useChatStore } from '../../../stores/chat.js'

const chat = useChatStore()

/** 当前选中的智能体 */
const agent = computed(() => chat.currentAgent())

const mcps = computed(() => agent.value?.mcp || [])
</script>

<style scoped>
.cap-chips {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  margin-bottom: 8px;
  min-width: 0;
}

.cap-chip {
  max-width: 240px;
}

.cap-empty {
  font-size: 11px;
  color: var(--color-text-3);
}
</style>
