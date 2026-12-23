<template>
  <el-dialog
    :model-value="modelValue"
    title="移动到..."
    width="520px"
    :close-on-click-modal="false"
    @update:model-value="$emit('update:modelValue', $event)"
    @open="onOpen"
  >
    <el-form label-width="80px" @submit.prevent>
      <el-form-item label="来源">
        <el-input :model-value="sourcePath" disabled />
      </el-form-item>
      <el-form-item label="目标目录" required>
        <el-cascader
          v-model="targetPath"
          :options="dirOptions"
          :props="{ checkStrictly: true, value: 'path', label: 'name', children: 'children', expandTrigger: 'hover' }"
          placeholder="选择目标目录（根目录用 '/'）"
          clearable
          filterable
          class="dir-cascader"
          @change="onCascaderChange"
        />
      </el-form-item>
      <el-form-item label="提示">
        <div class="tip">
          <el-icon><InfoFilled /></el-icon>
          <span v-if="isSourceDir">预置文件夹不可移动；普通目录不能在自身内部移动。</span>
          <span v-else>预置文件夹不可移出（但可在预置内移动到子目录）。</span>
        </div>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="$emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :loading="saving" :disabled="!targetPath" @click="onSubmit">移动</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, computed, nextTick, defineProps, defineEmits, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { InfoFilled } from '@element-plus/icons-vue'
import { workspaceApi } from '../../api/workspace.js'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  projectId: { type: String, required: true },
  sourcePath: { type: String, default: '' },
  isSourceDir: { type: Boolean, default: false },
  isSourcePreset: { type: Boolean, default: false },
  /** 全量目录树（从父组件传入），用于构建级联选择 */
  dirTree: { type: Array, default: () => [] },
})
const emit = defineEmits(['update:modelValue', 'moved'])

const targetPath = ref('')  // cascader 选中值（数组）
const saving = ref(false)

/**
 * 把扁平的目录树转成 cascader 用的 options：
 * - 把预置文件夹标记为 disabled（不能选为目录之外的"目标"）
 * - 把 sourcePath 及其子目录标记为 disabled（不能移到自身）
 */
const dirOptions = computed(() => buildCascaderOptions(props.dirTree, [''], props.sourcePath))

function buildCascaderOptions(nodes, parentParts, sourcePath) {
  const sourceNorm = sourcePath.replace(/\\/g, '/').replace(/^\/+|\/+$/g, '')
  return (nodes || []).filter(n => n.type === 'dir').map(n => {
    const myPath = parentParts.length === 1 && parentParts[0] === '' ? n.name : parentParts.join('/') + '/' + n.name
    const isDescendant = sourceNorm && (myPath === sourceNorm || myPath.startsWith(sourceNorm + '/'))
    // 预置文件夹禁止作为"移入目标"（除非来源是预置内的项目，允许在预置内移动）
    const isPreset = parentParts.length === 1 && parentParts[0] === '' && (
      // 顶层需要 vs presets list
      isInPreset(n.name)
    )
    return {
      path: myPath,
      name: n.name,
      children: (n.children || []).length ? buildCascaderOptions(n.children, [...parentParts, n.name], sourcePath) : undefined,
      // 自身或子目录不可选为目标；预置文件夹（顶层）禁止作为目标
      disabled: isDescendant || (parentParts.length === 1 && parentParts[0] === '' && isInPreset(n.name) && !isPresetSource(sourceNorm)),
    }
  })
}

function isInPreset(name) {
  // 与后端 preset 对齐
  const presets = [
    'AI-信息采集', 'AI-动态函数管理', 'AI-接口管理', 'AI-测试用例',
    'AI-环境变量', 'AI-自动化测试报告', 'AI-自动化测试用例',
    'AI-自动化测试编排', 'AI-自动化测试计划',
  ]
  return presets.includes(name)
}

function isPresetSource(sourceNorm) {
  if (!sourceNorm) return false
  const first = sourceNorm.split('/')[0]
  return isInPreset(first)
}

function onCascaderChange(v) {
  // cascader 选中的值是路径数组，保留
  if (Array.isArray(v) && v.length) {
    targetPath.value = v
  }
}

watch(() => props.modelValue, (v) => {
  if (v) targetPath.value = []
})

function onOpen() {
  targetPath.value = []
  nextTick(() => {})
}

async function onSubmit() {
  if (!Array.isArray(targetPath.value) || targetPath.value.length === 0) {
    ElMessage.warning('请选择目标目录')
    return
  }
  const targetDir = targetPath.value.join('/')
  saving.value = true
  try {
    const r = await workspaceApi.move(props.projectId, {
      path: props.sourcePath,
      targetDir,
    })
    if (!r.ok) { ElMessage.error(r.message || '移动失败'); return }
    ElMessage.success('已移动')
    emit('moved', r.item)
    emit('update:modelValue', false)
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.dir-cascader { width: 100%; }
.tip {
  display: flex; align-items: center; gap: 6px;
  font-size: 12px; color: var(--color-text-3);
  line-height: 1.6;
}
</style>