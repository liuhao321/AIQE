<template>
  <el-dialog
    :model-value="visible"
    @update:model-value="(v) => emit('update:visible', v)"
    title="立即执行"
    width="640px"
    :close-on-click-modal="false"
    @closed="onClosed"
  >
    <div class="confirm-body">
      <div class="confirm-hint">
        <el-icon><InfoFilled /></el-icon>
        <span>
          执行环境 <b>{{ envLabel || '未指定' }}</b> · {{ strategyLabelVal }} · {{ flowCount }} 个编排<span v-if="taskCount != null"> · {{ taskCount }} 个步骤</span>
        </span>
      </div>

      <div v-if="notices.length" class="preflight" role="status">
        <strong>执行前请确认</strong>
        <div v-for="note in notices" :key="note">{{ note }}</div>
      </div>
      <details class="advanced">
        <summary>高级设置与命令预览</summary>
        <el-form :model="form" label-position="top">
        <el-form-item label="项目工作空间">
          <el-input :model-value="projectDir" disabled>
            <template #append>只读</template>
          </el-input>
        </el-form-item>
        <el-form-item label="计划 ID">
          <el-input :model-value="planId" disabled>
            <template #append>只读</template>
          </el-input>
        </el-form-item>
        <el-form-item label="skills 目录（--skills-dir）">
          <el-input v-model="form.skillsDir" placeholder="例如 .aiqe\skills 或绝对路径" />
        </el-form-item>
        <el-form-item label="系统提示词（--system-prompt）">
          <el-input
            v-model="form.systemPrompt"
            type="textarea"
            :rows="4"
            placeholder="追加到 Agent system_prompt 末尾"
          />
        </el-form-item>
        <el-form-item>
          <div class="cmd-preview">
            <div class="cmd-line">
              <span class="cmd-label">预览命令：</span>
            </div>
            <pre class="cmd-body">{{ previewCommand }}</pre>
          </div>
        </el-form-item>
        </el-form>
      </details>
    </div>

    <template #footer>
      <el-button @click="emit('update:visible', false)">取消</el-button>
      <el-button type="primary" :loading="starting" @click="onConfirm">立即执行</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, reactive, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { InfoFilled } from '@element-plus/icons-vue'

const props = defineProps({
  visible: { type: Boolean, default: false },
  projectDir: { type: String, default: '' },
  planId: { type: String, default: '' },
  flowCount: { type: Number, default: 0 },
  envLabel: { type: String, default: '' },
  taskCount: Number,
  notices: { type: Array, default: () => [] },
  strategyMode: { type: String, default: 'serial' },
  starting: { type: Boolean, default: false },
})
const emit = defineEmits(['update:visible', 'confirm'])

const DEFAULT_PROMPT = '按任务类型使用执行器配置的工具。WEB 使用浏览器，APP 使用 Android 设备，API 按请求配置执行。逐项验证预期结果，工具不可用时如实报告。'

const form = reactive({
  skillsDir: '.aiqe\\skills',
  systemPrompt: DEFAULT_PROMPT,
})

function strategyLabel() {
  return props.strategyMode === 'parallel' ? '并行' : '串行'
}
const strategyLabelVal = computed(strategyLabel)

watch(
  () => props.visible,
  (v) => {
    if (v) {
      form.skillsDir = '.aiqe\\skills'
      form.systemPrompt = DEFAULT_PROMPT
    }
  }
)

const previewCommand = computed(() => {
  return [
    'aiqe-test-runner test',
    `  --project-dir "${props.projectDir}"`,
    `  --plan-id "${props.planId}"`,
    `  --skills-dir "${form.skillsDir}"`,
    `  --system-prompt "${form.systemPrompt.replace(/\n/g, ' ')}"`,
  ].join(' \\\n')
})

function onClosed() {
  form.skillsDir = '.aiqe\\skills'
  form.systemPrompt = DEFAULT_PROMPT
}

async function onConfirm() {
  if (!form.skillsDir.trim()) {
    ElMessage.warning('请填写 skills 目录')
    return
  }
  if (!form.systemPrompt.trim()) {
    ElMessage.warning('请填写系统提示词')
    return
  }
  emit('confirm', {
    skillsDir: form.skillsDir.trim(),
    systemPrompt: form.systemPrompt.trim(),
  })
}
</script>

<style scoped>
.advanced summary { cursor: pointer; padding: 8px 0; color: var(--color-text-2); }
.preflight {
  color: var(--color-text); padding: 12px 14px; line-height: 1.75; font-size: 13px;
  background: rgba(230, 162, 60, .09); border-left: 3px solid var(--el-color-warning);
  border-radius: var(--radius-sm); overflow-wrap: anywhere;
}
.preflight strong { color: var(--el-color-warning); }
.confirm-body { display: flex; flex-direction: column; gap: 4px; }
.confirm-hint {
  display: flex; align-items: flex-start; gap: 8px;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: rgba(0, 212, 255, 0.06);
  border: 1px dashed var(--color-border);
  color: var(--color-text-2);
  font-size: 13px;
  margin-bottom: 8px;
}
.confirm-hint .el-icon { color: var(--color-primary); margin-top: 2px; }
.confirm-hint b { color: var(--color-text); font-weight: 600; }

.cmd-preview {
  background: rgba(15, 23, 42, 0.4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  padding: 10px 12px;
}
html[data-theme="light"] .cmd-preview { background: rgba(248, 250, 252, 0.8); }
.cmd-line { margin-bottom: 6px; }
.cmd-label {
  font-size: 12px;
  color: var(--color-text-3);
  font-weight: 600;
}
.cmd-body {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--color-text-2);
  white-space: pre-wrap;
  word-break: break-all;
  line-height: 1.55;
}
</style>