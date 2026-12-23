<template>
  <div class="page-container">
    <!-- 操作栏：标题 + 数量 + 「!」悬停提示（左） / 按钮组（右），底部细分割线 -->
    <div class="page-action-bar">
      <div class="page-title-area">
        <h1 class="page-title">
          提示词中心
          <span class="count">共 {{ rows.length }} 条提示词</span>
          <el-tooltip placement="bottom" effect="dark" popper-class="action-hint-popper">
            <template #content>
              维护平台常用的系统提示词（名称 / 内容），供对话、自动化等能力按名称引用
            </template>
            <el-icon class="hint-icon"><InfoFilled /></el-icon>
          </el-tooltip>
        </h1>
      </div>
      <div class="right-actions">
        <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate">新增提示词</el-button>
      </div>
    </div>

    <div class="glass-card prompt-card">
      <!-- 表格 -->
      <el-table :data="rows" stripe v-loading="loading">
        <el-table-column prop="name" label="名称" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="cell-strong">{{ row.name }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="category" label="分类" width="120">
          <template #default="{ row }">
            <span class="text-3">{{ row.category || '未分类' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="内容摘要" min-width="320">
          <template #default="{ row }">
            <el-tooltip
              placement="top"
              effect="dark"
              popper-class="action-hint-popper"
              :disabled="!row.content"
            >
              <template #content>
                <div class="prompt-full">{{ row.content }}</div>
              </template>
              <span class="cell-summary">{{ row.contentSummary || '-' }}</span>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="200">
          <template #default="{ row }">
            <span class="text-3 mono" style="white-space: nowrap">{{ formatTime(row.updatedAt) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <div class="row-actions">
              <el-button size="small" @click="openEdit(row)">编辑</el-button>
              <el-button size="small" type="danger" @click="onDelete(row)">删除</el-button>
            </div>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无提示词，点击右上角「新增提示词」" />
        </template>
      </el-table>
    </div>

    <!-- 新增 / 编辑弹窗 -->
    <el-dialog
      v-model="dialogVisible"
      :title="editing ? '编辑提示词' : '新增提示词'"
      width="640px"
      :close-on-click-modal="false"
      @closed="onDialogClosed"
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="110px">
        <el-form-item label="提示词名称" prop="name">
          <el-input v-model="form.name" placeholder="例如：接口执行" maxlength="100" show-word-limit />
        </el-form-item>
        <el-form-item label="分类" prop="category">
          <el-select
            v-model="form.category"
            filterable
            allow-create
            default-first-option
            placeholder="选择或输入分类（需求 / 测试 / 自动化 / 数据与工具）"
            class="w-full"
          >
            <el-option v-for="c in categoryOptions" :key="c" :label="c" :value="c" />
          </el-select>
        </el-form-item>
        <el-form-item label="提示词内容" prop="content">
          <el-input
            v-model="form.content"
            type="textarea"
            :rows="10"
            resize="vertical"
            placeholder="请输入系统提示词内容"
            maxlength="10000"
            show-word-limit
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="onSubmit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Plus, InfoFilled } from '@element-plus/icons-vue'
import { promptApi } from '../../../api/prompt.js'

const rows = ref([])
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const editing = ref(null)          // null = 新增；对象 = 编辑
const formRef = ref(null)

// 表单用 reactive：模板里一律写 form.xxx（不要写 form.value.xxx）
const form = reactive({
  name: '',
  content: '',
  category: ''
})

/** 已有分类（去重，供下拉选择；也可以自己输入新分类） */
const categoryOptions = computed(() => {
  const set = new Set()
  for (const r of rows.value) {
    const c = (r.category || '').trim()
    if (c) set.add(c)
  }
  return [...set]
})

const rules = {
  name: [
    { required: true, message: '请输入提示词名称', trigger: 'blur' },
    { max: 100, message: '不能超过 100 字符', trigger: 'blur' }
  ],
  content: [
    { required: true, message: '请输入提示词内容', trigger: 'blur' }
  ]
}

async function load() {
  loading.value = true
  try {
    rows.value = await promptApi.list()
  } catch (e) {
    ElMessage.error(e.message || '加载失败')
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  Object.assign(form, { name: '', content: '', category: '' })
  dialogVisible.value = true
}

function openEdit(row) {
  editing.value = row
  Object.assign(form, {
    name: row.name || '',
    content: row.content || '',
    category: row.category || ''
  })
  dialogVisible.value = true
}

async function onSubmit() {
  try { await formRef.value.validate() } catch { return }
  saving.value = true
  const payload = {
    name: form.name.trim(),
    content: form.content,
    category: (form.category || '').trim()
  }
  const r = editing.value
    ? await promptApi.update(editing.value.id, payload)
    : await promptApi.add(payload)
  saving.value = false
  if (!r.ok) { ElMessage.error(r.message || '保存失败'); return }
  ElMessage.success(editing.value ? '已保存' : '已创建')
  dialogVisible.value = false
  load()
}

function onDialogClosed() {
  editing.value = null
  formRef.value?.clearValidate()
}

async function onDelete(row) {
  try {
    await ElMessageBox.confirm(
      `确定要删除提示词「${row.name}」吗？删除后不可恢复。`,
      '删除提示词',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch { return }   // 用户取消
  const r = await promptApi.remove(row.id)
  if (!r.ok) { ElMessage.error(r.message || '删除失败'); return }
  ElMessage.success('已删除')
  load()
}

// === 工具 ===
function formatTime(ts) {
  if (!ts) return '-'
  const d = new Date(ts)
  const p = (n) => (n < 10 ? '0' + n : '' + n)
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

onMounted(() => {
  load()
})
</script>

<style scoped>
/* ================= 操作栏（与模型中心一致） ================= */
.page-action-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px 16px;
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border);
}
.page-title-area {
  display: flex;
  align-items: baseline;
  gap: 16px;
  min-width: 0;
  flex-wrap: wrap;
}
.page-title {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: var(--color-text);
  display: flex;
  align-items: baseline;
  gap: 10px;
}
.page-title .count {
  font-size: 13px;
  font-weight: 400;
  color: var(--color-text-3);
}
/* 标题旁的「!」提示图标：悬停显示 tooltip */
.page-title .hint-icon {
  font-size: 16px;
  color: var(--color-text-3);
  cursor: help;
  transition: var(--transition);
}
.page-title .hint-icon:hover { color: var(--color-primary); }
.right-actions { display: flex; gap: 8px; margin-left: auto; }

/* 操作列：与模型中心一致（左对齐小号按钮组） */
.row-actions {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
}

.prompt-card { padding: 0; }
.cell-strong { font-weight: 600; color: var(--color-text); }
.cell-summary { color: var(--color-text-2); }
/* tooltip 内容被 teleport 到 body，scoped 样式命中不了 → 用 :global() */
:global(.prompt-full) {
  max-width: 520px;
  max-height: 320px;
  overflow-y: auto;
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.6;
}
</style>
