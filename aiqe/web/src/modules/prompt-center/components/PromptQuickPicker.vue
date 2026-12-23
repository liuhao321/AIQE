<!--
  modules/prompt-center/components/PromptQuickPicker.vue
  对话输入框旁的「提示词」快捷选择器

  用法（对话页 / 右侧面板共用）：
      <PromptQuickPicker v-model="input" @picked="focusInput" />

  行为：
  - 点按钮 → 弹出提示词中心里的所有提示词（名称 + 内容摘要，悬停看全文）
  - 选中一条 → 提示词内容**插到输入框最前面**（当系统提示词前缀用），
    用户原来写的话保留在后面，可以接着补充再一起发送
  - ↑↓ 选择 / Enter 插入 / Esc 关闭

  数据源：/api/prompts（提示词中心，见 prompt-center/SPEC.md）
-->
<template>
  <div ref="rootRef" class="prompt-picker" tabindex="-1" @keydown="onKeydown">
    <el-tooltip
      content="从提示词中心选一条提示词插入输入框"
      placement="top"
      :disabled="visible"
    >
      <el-button
        size="small"
        plain
        :icon="Document"
        :loading="loading"
        :disabled="disabled"
        @click="toggle"
      >
        {{ label }}
      </el-button>
    </el-tooltip>

    <div v-if="visible" class="prompt-popover">
      <div class="prompt-popover-title">
        {{ props.mode === 'select'
          ? '选择要启用的任务提示词（作为系统提示词注入本轮对话）'
          : '提示词中心 · ↑↓ 选择 · Enter 插入' }}
      </div>

      <template v-if="prompts.length">
        <div v-for="g in groups" :key="g.category" class="prompt-group">
          <div class="prompt-group-title">{{ g.category }}</div>
          <div
            v-for="p in g.items"
            :key="p.id"
            class="prompt-item"
            :class="{ active: flatIndex(p) === activeIndex }"
            @mouseenter="activeIndex = flatIndex(p)"
            @mousedown.prevent="pick(p)"
          >
            <span class="prompt-item-name">{{ p.name }}</span>
            <span class="prompt-item-summary">{{ p.contentSummary || '（无内容）' }}</span>
          </div>
        </div>
      </template>

      <div v-else class="prompt-popover-empty">
        <span>{{ emptyText }}</span>
        <el-button link type="primary" size="small" @click="goPromptCenter">
          去提示词中心
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { useRouter } from 'vue-router'
import { Document } from '@element-plus/icons-vue'

import { promptApi } from '../../../api/prompt.js'

const props = defineProps({
  /** 输入框当前内容（v-model） */
  modelValue: { type: String, default: '' },
  /** 对话进行中 / 智能体锁定时禁用 */
  disabled: { type: Boolean, default: false },
  /** insert = 插进输入框（默认）；select = 选出来交给调用方（作为系统提示词注入） */
  mode: { type: String, default: 'insert' },
  /** 按钮文案 */
  label: { type: String, default: '提示词' },
})

const emit = defineEmits(['update:modelValue', 'picked', 'select', 'open'])

const router = useRouter()
const rootRef = ref(null)
const visible = ref(false)
const loading = ref(false)
const prompts = ref([])
const activeIndex = ref(0)

/** 按分类分组（分类顺序 = 提示词在库里的出现顺序） */
const groups = computed(() => {
  const order = []
  const map = new Map()
  for (const p of prompts.value) {
    const c = (p.category || '').trim() || '未分类'
    if (!map.has(c)) {
      map.set(c, [])
      order.push(c)
    }
    map.get(c).push(p)
  }
  return order.map((c) => ({ category: c, items: map.get(c) }))
})

/** 提示词在扁平列表里的序号（键盘上下键用） */
function flatIndex(p) {
  return prompts.value.findIndex((x) => x.id === p.id)
}

/** 空态文案：区分「提示词中心是空的」和「加载失败」 */
const emptyText = computed(() =>
  loading.value ? '加载中…' : '提示词中心还没有提示词',
)

async function loadPrompts() {
  loading.value = true
  try {
    prompts.value = (await promptApi.list()) || []
    activeIndex.value = 0
  } catch (e) {
    prompts.value = []
    ElMessage.error(e?.message || '加载提示词失败')
  } finally {
    loading.value = false
  }
}

function toggle() {
  if (visible.value) {
    close()
    return
  }
  visible.value = true
  // 每次打开都重新拉一次 —— 提示词中心可能刚改过
  loadPrompts()
  emit('open')
  nextTick(() => rootRef.value?.focus())
}

function close() {
  visible.value = false
}

/**
 * 选中一条提示词 → 内容插到输入框最前面
 *
 * - 输入框为空 → 直接放提示词内容
 * - 输入框已有内容 → 提示词在前、原有内容在后（提示词当系统提示词前缀用）
 */
function pick(p) {
  const content = (p.content || '').trim()
  if (!content) {
    ElMessage.warning(`提示词「${p.name}」没有内容`)
    return
  }
  // select 模式：不插输入框，交给调用方（通常作为系统提示词注入）
  if (props.mode === 'select') {
    emit('select', p)
    close()
    return
  }
  const current = (props.modelValue || '').trim()
  emit('update:modelValue', current ? `${content}\n\n${current}` : content)
  emit('picked', p)
  close()
  ElMessage.success(`已插入提示词「${p.name}」`)
}

/** ↑↓ 选择 · Enter 插入 · Esc 关闭 */
function onKeydown(e) {
  if (!visible.value) return
  if (e.key === 'Escape') {
    e.preventDefault()
    close()
    return
  }
  if (!prompts.value.length) return
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    activeIndex.value = (activeIndex.value + 1) % prompts.value.length
    return
  }
  if (e.key === 'ArrowUp') {
    e.preventDefault()
    activeIndex.value =
      (activeIndex.value - 1 + prompts.value.length) % prompts.value.length
    return
  }
  if (e.key === 'Enter' || e.key === 'Tab') {
    e.preventDefault()
    pick(prompts.value[activeIndex.value])
  }
}

/** 空态里的「去提示词中心」 */
function goPromptCenter() {
  close()
  router.push('/prompt-center').catch(() => {})
}

/** 点面板外面 → 收起 */
function onDocClick(e) {
  if (!visible.value) return
  if (rootRef.value && !rootRef.value.contains(e.target)) close()
}

onMounted(() => {
  document.addEventListener('click', onDocClick)
})

onUnmounted(() => {
  document.removeEventListener('click', onDocClick)
})
</script>

<style scoped>
.prompt-picker {
  position: relative;
  flex: none;
  outline: none;
}

/* 弹层相对按钮向上展开（输入区在底部，往上不会挡住消息） */
.prompt-popover {
  position: absolute;
  bottom: calc(100% + 6px);
  left: 0;
  z-index: 40;
  width: 340px;
  max-width: calc(100vw - 48px);
  max-height: 260px;
  overflow-y: auto;
  padding: 6px;
  border: 1px solid var(--color-border-glow);
  border-radius: var(--radius-sm);
  background: #1e293b;
  box-shadow: 0 -8px 24px rgba(0, 0, 0, 0.4);
}

.prompt-popover-title {
  padding: 4px 8px 6px;
  font-size: 11px;
  color: var(--color-text-3);
  border-bottom: 1px solid var(--color-border);
  margin-bottom: 4px;
}

.prompt-item {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 4px;
  cursor: pointer;
  min-width: 0;
}

.prompt-item.active {
  background: rgba(0, 212, 255, 0.12);
}

.prompt-item-name {
  flex: none;
  max-width: 45%;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.prompt-item-summary {
  flex: 1;
  min-width: 0;
  font-size: 12px;
  color: var(--color-text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.prompt-popover-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 14px 8px;
  font-size: 12px;
  color: var(--color-text-3);
  text-align: center;
}

/* 浅色主题：弹层换浅底（文字仍是黑色，由主题变量保证） */
html[data-theme='light'] .prompt-popover {
  background: #ffffff;
  border-color: rgba(15, 30, 60, 0.12);
  box-shadow: 0 -8px 24px rgba(15, 30, 60, 0.14);
}

html[data-theme='light'] .prompt-item.active {
  background: rgba(14, 165, 233, 0.10);
}

/* ---------- 按分类分组 ---------- */
.prompt-group + .prompt-group {
  margin-top: 6px;
  padding-top: 6px;
  border-top: 1px solid var(--el-border-color-lighter);
}
.prompt-group-title {
  padding: 4px 10px;
  font-size: 11px;
  line-height: 16px;
  color: var(--el-text-color-secondary);
  letter-spacing: 0.4px;
}
</style>
