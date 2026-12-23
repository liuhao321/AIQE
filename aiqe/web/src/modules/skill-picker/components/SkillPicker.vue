<!--
  components/SkillPicker.vue — 技能快捷选择（对话输入栏底部）

  列出**当前项目**的 Skill（来自「Skill 中心」GET /api/skills?projectId=xxx），
  点一个就往输入框里插入 `/<技能名>` —— 后端 chat.service 的 parse_slash_skills()
  会把消息开头的 `/技能名` 临时装载成 AgentScope Skill。

  为什么需要它：
  录制的驱动入口（界面录制 / 抓包录制）本身没有页面按钮，
  必须由 AI 通过 Bash 调本机的录制 CLI 才会真的拉起浏览器。
  这个按钮把「挑技能」这一步交给页面，用户不必回忆技能名。

  技能名 = 目录名，直接用后端返回的 name。
-->
<template>
  <div class="skill-picker">
    <el-popover
      placement="top-start"
      :width="320"
      trigger="click"
      popper-class="skill-popover"
    >
      <template #reference>
        <el-button
          size="small"
          plain
          :icon="Collection"
          :disabled="!projectId"
          :loading="loading"
        >
          技能
        </el-button>
      </template>

      <div class="sk-pop">
        <div class="sk-pop-head">
          <span class="sk-pop-title">选择技能（插入 /技能名）</span>
          <el-button size="small" text :disabled="!skills.length" @click="load">刷新</el-button>
        </div>

        <el-input
          v-model="keyword"
          size="small"
          placeholder="搜索技能名或说明"
          clearable
          class="sk-pop-search"
        />

        <div v-loading="loading" class="sk-pop-list">
          <div v-if="!filtered.length && !loading" class="sk-pop-empty">
            当前项目还没有技能，先去「Skill 中心」添加或上传
          </div>
          <button
            v-for="s in filtered"
            :key="s.name"
            type="button"
            class="sk-item"
            @click="pick(s)"
          >
            <span class="sk-item-name">/{{ s.name }}</span>
            <span class="sk-item-desc">{{ s.description || '（无说明）' }}</span>
          </button>
        </div>
      </div>
    </el-popover>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { Collection } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { skillApi } from '../../../api/skill.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'

const props = defineProps({
  modelValue: { type: String, default: '' },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'open', 'picked'])

const projectStore = useCurrentProjectStore()
const projectId = computed(() => projectStore.currentProjectId || '')
const skills = ref([])
const loading = ref(false)
const keyword = ref('')

const filtered = computed(() => {
  const k = keyword.value.trim().toLowerCase()
  if (!k) return skills.value
  return skills.value.filter(
    s => (s.name || '').toLowerCase().includes(k)
      || (s.description || '').toLowerCase().includes(k)
  )
})

async function load() {
  if (!projectId.value) {
    skills.value = []
    return
  }
  loading.value = true
  try {
    const list = await skillApi.list(projectId.value)
    skills.value = Array.isArray(list) ? list : []
  } catch {
    skills.value = []
  } finally {
    loading.value = false
  }
}

function pick(s) {
  const cmd = `/${s.name}`
  const cur = props.modelValue || ''
  // 已经有内容就换行追加；否则直接放进去
  emit('update:modelValue', cur ? `${cur.replace(/\s+$/, '')}\n${cmd} ` : `${cmd} `)
  emit('picked', s)
  ElMessage.success(`已插入 ${cmd}`)
}

watch(projectId, load)
onMounted(load)

defineExpose({ load })
</script>

<style scoped>
.sk-pop-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}
.sk-pop-title {
  font-size: 12px;
  color: var(--color-text-2);
  font-weight: 600;
}
.sk-pop-search {
  margin-bottom: 8px;
}
.sk-pop-list {
  max-height: 320px;
  overflow-y: auto;
}
.sk-pop-empty {
  padding: 14px 8px;
  font-size: 12px;
  color: var(--color-text-3);
  text-align: center;
}
.sk-item {
  display: block;
  width: 100%;
  text-align: left;
  border: none;
  background: transparent;
  padding: 7px 8px;
  border-radius: var(--radius-sm);
  cursor: pointer;
}
.sk-item:hover {
  background: var(--bg-hover);
}
.sk-item-name {
  display: block;
  font-size: 12px;
  color: var(--color-primary);
  font-family: var(--font-mono);
}
.sk-item-desc {
  display: block;
  font-size: 11px;
  color: var(--color-text-3);
  margin-top: 2px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
