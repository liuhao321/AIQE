<template>
  <div class="page-container">
    <!-- 操作栏：标题 + 数量 + 「!」悬停提示（左） / 按钮组（右），底部细分割线 -->
    <div class="page-action-bar">
      <div class="page-title-area">
        <h1 class="page-title">
          模型中心
          <span class="count">共 {{ rows.length }} 个模型配置</span>
          <el-tooltip placement="bottom" effect="dark" popper-class="action-hint-popper">
            <template #content>
              维护平台可用的 AI 模型接口配置（名称 / 接口类型 / 模型代码 / URL / Key），本期仅做配置管理
            </template>
            <el-icon class="hint-icon"><InfoFilled /></el-icon>
          </el-tooltip>
        </h1>
      </div>
      <div class="right-actions">
        <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate">新增模型</el-button>
      </div>
    </div>

    <div class="glass-card model-card">
      <!-- 表格 -->
      <el-table :data="rows" stripe v-loading="loading">
        <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="cell-strong">{{ row.name }}</span>
          </template>
        </el-table-column>
        <el-table-column label="接口类型" width="150">
          <template #default="{ row }">{{ providerLabel(row.provider) }}</template>
        </el-table-column>
        <el-table-column prop="modelCode" label="模型代码" min-width="140" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="mono">{{ row.modelCode }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="baseUrl" label="URL" min-width="200" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="mono">{{ row.baseUrl || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="Key" width="150">
          <template #default="{ row }">
            <span class="mono" :class="row.hasApiKey ? '' : 'text-3'">{{ row.apiKeyMasked || '未配置' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="是否默认" width="100" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.isDefault" type="warning" size="small" effect="dark">默认</el-tag>
            <span v-else class="text-3">否</span>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="180">
          <template #default="{ row }">
            <span class="text-3 mono">{{ formatTime(row.updatedAt) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }">
            <div class="row-actions">
              <el-button size="small" @click="openEdit(row)">编辑</el-button>
              <el-button size="small" type="warning" :disabled="row.isDefault" @click="onSetDefault(row)">
                设为默认
              </el-button>
              <el-button size="small" type="danger" @click="onDelete(row)">删除</el-button>
            </div>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无模型配置，点击右上角「新增模型」" />
        </template>
      </el-table>
    </div>

    <!-- 新增 / 编辑弹窗 -->
    <el-dialog
      v-model="dialogVisible"
      :title="editing ? '编辑模型' : '新增模型'"
      width="560px"
      :close-on-click-modal="false"
      @closed="onDialogClosed"
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-form-item label="名称" prop="name">
          <el-input v-model="form.name" placeholder="例如：GPT-4" maxlength="100" show-word-limit />
        </el-form-item>
        <el-form-item label="接口类型" prop="provider">
          <el-select v-model="form.provider" placeholder="请选择接口类型" style="width: 100%;">
            <el-option v-for="p in providerOptions" :key="p.value" :label="p.label" :value="p.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="模型代码" prop="model_code">
          <el-input v-model="form.model_code" placeholder="例如：gpt-4" maxlength="100" show-word-limit />
        </el-form-item>
        <el-form-item label="URL" prop="base_url">
          <el-input v-model="form.base_url" placeholder="例如：https://api.openai.com/v1" maxlength="500" />
        </el-form-item>
        <el-form-item label="Key" prop="api_key">
          <el-input
            v-model="form.api_key"
            type="password"
            show-password
            :placeholder="keyPlaceholder"
            maxlength="500"
          />
          <div class="form-tip">{{ keyTip }}</div>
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
import { modelApi, FALLBACK_PROVIDERS } from '../../../api/model.js'

const rows = ref([])
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const editing = ref(null)          // null = 新增；对象 = 编辑
const formRef = ref(null)
const providerOptions = ref(FALLBACK_PROVIDERS)

// 表单用 reactive：模板里一律写 form.xxx（不要写 form.value.xxx）
const form = reactive({
  name: '',
  provider: '',
  model_code: '',
  base_url: '',
  api_key: ''
})

const rules = {
  name: [
    { required: true, message: '请输入模型名称', trigger: 'blur' },
    { max: 100, message: '不能超过 100 字符', trigger: 'blur' }
  ],
  provider: [
    { required: true, message: '请选择接口类型', trigger: 'change' }
  ],
  model_code: [
    { required: true, message: '请输入模型代码', trigger: 'blur' },
    { max: 100, message: '不能超过 100 字符', trigger: 'blur' }
  ]
}

const keyPlaceholder = computed(() =>
  editing.value ? `留空则保持原密钥不变（原密钥 ${editing.value.apiKeyMasked || '未配置'}）` : '例如：sk-...'
)
const keyTip = computed(() =>
  editing.value
    ? '出于安全考虑不展示原密钥；不填则沿用原密钥，填写则覆盖。'
    : '密钥仅保存在后端，页面上只做脱敏展示。'
)

function providerLabel(value) {
  const hit = providerOptions.value.find(p => p.value === value)
  return hit ? hit.label : (value || '-')
}

async function load() {
  loading.value = true
  try {
    rows.value = await modelApi.list()
  } catch (e) {
    ElMessage.error(e.message || '加载失败')
  } finally {
    loading.value = false
  }
}

async function loadProviders() {
  try {
    providerOptions.value = await modelApi.providers()
  } catch {
    providerOptions.value = FALLBACK_PROVIDERS
  }
}

function openCreate() {
  editing.value = null
  Object.assign(form, { name: '', provider: '', model_code: '', base_url: '', api_key: '' })
  dialogVisible.value = true
}

function openEdit(row) {
  editing.value = row
  Object.assign(form, {
    name: row.name || '',
    provider: row.provider || '',
    model_code: row.modelCode || '',
    base_url: row.baseUrl || '',
    api_key: ''   // 不回填明文密钥；留空 = 保持原值
  })
  dialogVisible.value = true
}

async function onSubmit() {
  try { await formRef.value.validate() } catch { return }
  saving.value = true
  const payload = {
    name: form.name.trim(),
    provider: form.provider,
    model_code: form.model_code.trim(),
    base_url: form.base_url.trim(),
    api_key: form.api_key.trim()
  }
  const r = editing.value
    ? await modelApi.update(editing.value.id, payload)
    : await modelApi.add(payload)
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
      `确定要删除模型配置「${row.name}」吗？删除后不可恢复。`,
      '删除模型',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch { return }   // 用户取消
  const r = await modelApi.remove(row.id)
  if (!r.ok) { ElMessage.error(r.message || '删除失败'); return }
  ElMessage.success('已删除')
  load()
}

async function onSetDefault(row) {
  const r = await modelApi.setDefault(row.id)
  if (!r.ok) { ElMessage.error(r.message || '设置失败'); return }
  ElMessage.success(`已将「${row.name}」设为默认`)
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
  loadProviders()
  load()
})
</script>

<style scoped>
/* ================= 操作栏（与环境页一致） ================= */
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

/* 操作列：与 MCP 中心一致（左对齐小号按钮组） */
.row-actions {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
}

.model-card { padding: 0; }
.cell-strong { font-weight: 600; color: var(--color-text); }
.form-tip {
  font-size: 12px;
  color: var(--color-text-3);
  margin-top: 4px;
  line-height: 1.5;
}
</style>
