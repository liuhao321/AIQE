<!--
  components/AgentPicker.vue — 智能体选择（对话页顶部）

  选中后只读展示该智能体的摘要：绑定模型名 / Skill 数 / MCP 数（+ 系统提示词预览）。
  切换智能体 = 换会话上下文（对话归档目录跟着换），由 agentSession store 统一处理。
-->
<template>
  <div class="agent-picker">
    <el-select
      :model-value="chat.agentId || ''"
      class="agent-select"
      size="small"
      :loading="chat.loadingAgents"
      :disabled="chat.sending || sessionStore.restoring || !chat.agents.length"
      :placeholder="chat.agents.length ? '选择智能体' : '当前项目没有智能体'"
      @change="onChange"
    >
      <el-option label="默认对话" value="" />
      <el-option v-for="a in chat.agents" :key="a.id" :label="a.name" :value="a.id">
        <span class="opt-name">{{ a.name }}</span>
        <span class="opt-extra">{{ a.modelName || '未绑定模型' }}</span>
      </el-option>
    </el-select>

    <!-- 只读摘要：绑定了什么 -->
    <div v-if="agent" class="agent-summary">
      <el-tag size="small" type="info" effect="plain">
        模型：{{ agent.modelName || '未绑定' }}
      </el-tag>
      <el-tag size="small" effect="plain">Skill {{ skills.length }}</el-tag>
      <el-tag size="small" effect="plain">MCP {{ mcps.length }}</el-tag>
      <el-tooltip v-if="agent.systemPrompt" :content="promptPreview" placement="bottom">
        <el-tag size="small" type="warning" effect="plain" class="prompt-tag">
          系统提示词
        </el-tag>
      </el-tooltip>
    </div>
    <span v-else class="agent-hint">默认对话：不绑定智能体，走平台默认模型与提示词</span>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { ElMessage } from 'element-plus'

import { useAgentSessionStore } from '../../../stores/agentSession.js'
import { useChatStore } from '../../../stores/chat.js'

const chat = useChatStore()
const sessionStore = useAgentSessionStore()

/** 当前选中的智能体 */
const agent = computed(() => chat.currentAgent())

const skills = computed(() => agent.value?.skills || [])
const mcps = computed(() => agent.value?.mcp || [])

/** 系统提示词预览（只给开头一段，完整内容用 tooltip 看） */
const promptPreview = computed(() => {
  const text = (agent.value?.systemPrompt || '').trim()
  if (!text) return ''
  return text.length > 200 ? `${text.slice(0, 200)}…` : text
})

/** 切换智能体 → 换一段对话（会话上下文跟着换） */
function onChange(agentId) {
  sessionStore.selectAgent(agentId || '')
  ElMessage.success(agentId ? '已切换智能体，将开启新会话' : '已切回默认对话，将开启新会话')
}
</script>

<style scoped>
.agent-picker {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  min-width: 0;
}

.agent-select {
  width: 200px;
  flex: none;
}

.agent-select :deep(.el-select__placeholder),
.agent-select :deep(.el-select__selected-item) {
  font-size: 12px;
}

/* 下拉项：名称 + 绑定的模型名 */
.opt-name {
  margin-right: 8px;
  font-size: 13px;
  color: var(--color-text);
}

.opt-extra {
  float: right;
  margin-left: 16px;
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--color-text-3);
}

.agent-summary {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  flex-wrap: wrap;
}

.prompt-tag {
  cursor: help;
}

.agent-hint {
  font-size: 12px;
  color: var(--color-text-3);
}
</style>
