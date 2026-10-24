<template>
  <el-dialog
    :model-value="visible"
    @update:model-value="(v) => emit('update:visible', v)"
    :title="dialogTitle"
    width="720px"
    :close-on-click-modal="false"
    @open="onOpen"
  >
    <div class="runs-hint">
      <el-icon><InfoFilled /></el-icon>
      <span>
        数据来源：<code>AI-自动化测试报告/{{ plan?.id || '{计划ID}' }}/</code>
      </span>
    </div>

    <el-table
      v-loading="loading"
      :data="runs"
      stripe
      border
      max-height="420"
      empty-text="暂无执行记录（该计划还未执行过）"
    >
      <el-table-column label="执行批次号" min-width="180">
        <template #default="{ row }">
          <code class="batch-cell">{{ row.id }}</code>
        </template>
      </el-table-column>
      <el-table-column label="执行结果" width="120" align="center">
        <template #default="{ row }">
          <el-tag size="small" :type="statusTag(row.status).type" effect="plain">
            {{ statusTag(row.status).label }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="执行时间" min-width="170">
        <template #default="{ row }">
          <span class="time-cell">{{ row.executionAt || '-' }}</span>
        </template>
      </el-table-column>
    </el-table>

    <template #footer>
      <el-button @click="emit('update:visible', false)">关闭</el-button>
      <el-button :icon="Refresh" :loading="loading" @click="loadRuns">刷新</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { InfoFilled, Refresh } from '@element-plus/icons-vue'
import { automationReportApi } from '../../../api/automation-report.js'

const props = defineProps({
  visible: { type: Boolean, default: false },
  projectId: { type: String, default: '' },
  plan: { type: Object, default: null },   // {id, name}
})
const emit = defineEmits(['update:visible'])

const loading = ref(false)
const runs = ref([])

const dialogTitle = computed(() =>
  `执行记录 · ${props.plan?.name || props.plan?.id || ''}`
)

function statusTag(status) {
  if (status === 'passed') return { label: '通过', type: 'success' }
  if (status === 'mixed') return { label: '部分失败', type: 'warning' }
  if (status === 'broken') return { label: '失败', type: 'danger' }
  return { label: '未知', type: 'info' }
}

async function loadRuns() {
  if (!props.projectId || !props.plan?.id) {
    runs.value = []
    return
  }
  loading.value = true
  try {
    const r = await automationReportApi.listExecutions(props.projectId, props.plan.id)
    if (r.ok) {
      runs.value = Array.isArray(r.data) ? r.data : []
    } else {
      // 计划从未执行过 → AI-自动化测试报告/{id} 目录不存在，按空处理
      runs.value = []
      if (r.message && !String(r.message).includes('不存在')) {
        ElMessage.error(r.message || '加载执行记录失败')
      }
    }
  } catch (e) {
    runs.value = []
    ElMessage.error(e?.message || '加载执行记录失败')
  } finally {
    loading.value = false
  }
}

function onOpen() {
  loadRuns()
}
</script>

<style scoped>
.runs-hint {
  display: flex; align-items: center; gap: 6px;
  color: var(--color-text-3);
  font-size: 12.5px;
  margin-bottom: 12px;
}
.runs-hint .el-icon { color: var(--color-primary); }
.runs-hint code {
  font-family: var(--font-mono);
  color: var(--color-primary);
  background: rgba(0, 212, 255, 0.08);
  padding: 1px 5px;
  border-radius: 3px;
  font-size: 12px;
}
.batch-cell {
  font-family: var(--font-mono);
  font-size: 12.5px;
  color: var(--color-primary);
}
.time-cell {
  font-family: var(--font-mono);
  font-size: 12.5px;
  color: var(--color-text-2);
}
</style>
