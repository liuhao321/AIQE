<template>
  <el-dialog
    :model-value="modelValue"
    title="重命名"
    width="440px"
    :close-on-click-modal="false"
    @update:model-value="$emit('update:modelValue', $event)"
    @open="onOpen"
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="80px" @submit.prevent>
      <el-form-item label="原名">
        <el-input :model-value="form.oldName" disabled />
      </el-form-item>
      <el-form-item label="新名称" prop="newName">
        <el-input
          ref="nameInput"
          v-model="form.newName"
          :placeholder="form.isFile ? '新名称（含扩展名）' : '新名称'"
          maxlength="100"
          show-word-limit
          clearable
          @keyup.enter="onSubmit"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="$emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :loading="saving" @click="onSubmit">重命名</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, reactive, nextTick, defineProps, defineEmits } from 'vue'
import { ElMessage } from 'element-plus'
import { workspaceApi } from '../../api/workspace.js'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  projectId: { type: String, required: true },
  path: { type: String, required: true },
  oldName: { type: String, default: '' },
  isFile: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'renamed'])

const formRef = ref(null)
const nameInput = ref(null)
const saving = ref(false)
const form = reactive({ newName: '', oldName: '', isFile: false })
const rules = {
  newName: [
    { required: true, message: '请输入新名称', trigger: 'blur' },
    {
      validator: (_, v, cb) => {
        if (!v) return cb()
        if (/[\/\\:*?"<>|]/.test(v)) return cb(new Error('不能包含 / \\ : * ? " < > | 等特殊字符'))
        if (v === props.oldName) return cb(new Error('新名称不能与原名相同'))
        cb()
      },
      trigger: 'blur',
    },
  ],
}

function onOpen() {
  form.newName = props.oldName || ''
  form.oldName = props.oldName || ''
  form.isFile = props.isFile
  nextTick(() => {
    nameInput.value?.focus?.()
    // 选中文件名（不含扩展名）以便直接覆盖
    if (props.isFile && props.oldName.includes('.')) {
      const lastDot = props.oldName.lastIndexOf('.')
      const inp = nameInput.value?.$el?.querySelector?.('input')
      if (inp) inp.setSelectionRange(0, lastDot)
    }
  })
}

async function onSubmit() {
  try { await formRef.value.validate() } catch { return }
  saving.value = true
  try {
    const r = await workspaceApi.rename(props.projectId, {
      path: props.path,
      newName: form.newName.trim(),
    })
    if (!r.ok) { ElMessage.error(r.message || '重命名失败'); return }
    ElMessage.success(`已重命名为「${form.newName}」`)
    emit('renamed', r.item)
    emit('update:modelValue', false)
  } finally {
    saving.value = false
  }
}
</script>