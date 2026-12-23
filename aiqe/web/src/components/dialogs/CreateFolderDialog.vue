<template>
  <el-dialog
    :model-value="modelValue"
    title="新建文件夹"
    width="440px"
    :close-on-click-modal="false"
    @update:model-value="$emit('update:modelValue', $event)"
    @open="onOpen"
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="80px" @submit.prevent>
      <el-form-item label="父目录" prop="parentPath">
        <el-input :model-value="form.parentPath" disabled placeholder="工作空间根目录" />
      </el-form-item>
      <el-form-item label="文件夹名" prop="name">
        <el-input
          ref="nameInput"
          v-model="form.name"
          placeholder="例如：正常用例 / 边界用例"
          maxlength="100"
          show-word-limit
          clearable
          @keyup.enter="onSubmit"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="$emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :loading="saving" @click="onSubmit">创建</el-button>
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
  parentPath: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue', 'created'])

const formRef = ref(null)
const nameInput = ref(null)
const saving = ref(false)
const form = reactive({ parentPath: '', name: '' })
const rules = {
  name: [
    { required: true, message: '请输入文件夹名', trigger: 'blur' },
    {
      validator: (_, v, cb) => {
        if (!v) return cb()
        if (/[\/\\:*?"<>|]/.test(v)) return cb(new Error('不能包含 / \\ : * ? " < > | 等特殊字符'))
        cb()
      },
      trigger: 'blur',
    },
  ],
}

function onOpen() {
  form.parentPath = props.parentPath || ''
  form.name = ''
  nextTick(() => nameInput.value?.focus?.())
}

async function onSubmit() {
  try { await formRef.value.validate() } catch { return }
  saving.value = true
  try {
    const r = await workspaceApi.mkdir(props.projectId, {
      parentPath: form.parentPath,
      name: form.name.trim(),
    })
    if (!r.ok) { ElMessage.error(r.message || '创建失败'); return }
    ElMessage.success(`已创建文件夹「${form.name}」`)
    emit('created', r.item)
    emit('update:modelValue', false)
  } finally {
    saving.value = false
  }
}
</script>