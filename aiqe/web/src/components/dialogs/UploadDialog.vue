<template>
  <el-dialog
    :model-value="modelValue"
    title="上传文件"
    width="560px"
    :close-on-click-modal="false"
    @update:model-value="$emit('update:modelValue', $event)"
    @open="onOpen"
  >
    <el-form label-width="80px">
      <el-form-item label="父目录">
        <el-input :model-value="parentPath || '工作空间根目录'" disabled />
      </el-form-item>
      <el-form-item label="文件">
        <el-upload
          ref="uploadRef"
          drag
          multiple
          :auto-upload="false"
          :show-file-list="true"
          :limit="50"
          :on-exceed="onExceed"
          :on-change="onFileChange"
          :on-remove="onFileRemove"
          :file-list="fileList"
          accept="*"
        >
          <el-icon class="upload-icon"><UploadFilled /></el-icon>
          <div class="upload-text">点击或拖拽文件到此处（最多 50 个，单文件 ≤ 20MB）</div>
        </el-upload>
      </el-form-item>
      <el-form-item label="同名文件">
        <el-switch
          v-model="overwrite"
          active-text="覆盖已存在"
          inactive-text="拒绝同名"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="$emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :loading="uploading" :disabled="!fileList.length" @click="onSubmit">
        上传 {{ fileList.length }} 个文件
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, defineProps, defineEmits } from 'vue'
import { ElMessage } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import { workspaceApi } from '../../api/workspace.js'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  projectId: { type: String, required: true },
  parentPath: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue', 'uploaded'])

const uploadRef = ref(null)
const fileList = ref([])
const overwrite = ref(false)
const uploading = ref(false)

function onOpen() {
  fileList.value = []
  overwrite.value = false
}

function onFileChange(file, list) {
  fileList.value = list
}

function onFileRemove(file, list) {
  fileList.value = list
}

function onExceed() {
  ElMessage.warning('一次最多上传 50 个文件，请先移除部分文件')
}

async function onSubmit() {
  if (!fileList.value.length) {
    ElMessage.warning('请先选择文件')
    return
  }
  uploading.value = true
  try {
    // el-upload 的 fileList 项是 raw File 对象（在 .raw 上）
    const files = fileList.value.map(f => f.raw).filter(Boolean)
    const r = await workspaceApi.upload(props.projectId, {
      parentPath: props.parentPath,
      files,
      overwrite: overwrite.value,
    })
    if (!r.ok) { ElMessage.error(r.message || '上传失败'); return }
    ElMessage.success(`已上传 ${r.count} 个文件`)
    emit('uploaded', r)
    emit('update:modelValue', false)
  } finally {
    uploading.value = false
  }
}
</script>

<style scoped>
.upload-icon { font-size: 48px; color: var(--color-primary); }
.upload-text { font-size: 13px; color: var(--color-text-3); margin-top: 8px; }
:deep(.el-upload-dragger) {
  background: rgba(2, 6, 23, 0.4) !important;
  border-color: var(--color-border) !important;
}
:deep(.el-upload-dragger:hover) {
  border-color: var(--color-primary) !important;
  background: rgba(0, 212, 255, 0.05) !important;
}
</style>