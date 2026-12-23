<template>
  <div class="variables" ref="container">
    <div class="bar">
      <h2>环境变量 <small>{{ list.length }} 项</small></h2>
      <el-input v-model="filterText" placeholder="搜索变量名或说明" clearable style="width:min(100%,210px)">
        <template #prefix><el-icon><Search /></el-icon></template>
      </el-input>
      <div class="grow" />
      <el-button @click="onReload" :loading="loading">
        <el-icon><Refresh /></el-icon><span>刷新</span>
      </el-button>
      <el-button type="primary" @click="openCreate">
        <el-icon><Plus /></el-icon><span>新增变量</span>
      </el-button>
      <el-button @click="openBulk">
        <el-icon><Files /></el-icon><span>批量新增</span>
      </el-button>
    </div>

    <el-alert v-if="error" type="error" :title="error" :closable="false"/>
    <el-table v-else :data="filtered" v-loading="loading" stripe max-height="510"
      :empty-text="filterText ? '没有匹配的变量' : '此环境暂无变量，可新增或批量导入'">
      <el-table-column prop="key" :label="compact ? '变量名 / 变量值' : '变量名'" :min-width="compact ? 115 : 156">
        <template #default="{ row }">
          <code class="k">{{ row.key }}</code>
          <template v-if="compact">
            <div class="val">{{ displayValue(row) }}</div>
            <div class="muted">{{ row.description }}</div>
          </template>
        </template>
      </el-table-column>
      <el-table-column v-if="!compact" prop="description" label="说明" min-width="145" show-overflow-tooltip>
        <template #default="{ row }">
          <span v-if="row.description">{{ row.description }}</span>
          <span v-else class="muted">（无说明）</span>
        </template>
      </el-table-column>
      <el-table-column v-if="!compact" prop="value" label="变量值" min-width="170">
        <template #default="{ row }">
          <span v-if="row.value" class="val">{{ displayValue(row) }}</span>
          <span v-else class="muted">（空）</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" :width="compact ? 118 : 152" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-button size="small" type="primary" link :icon="Edit" @click="openEdit(row)">编辑</el-button>
            <el-button size="small" type="danger" link :icon="Delete" @click="onDelete(row)">删除</el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>

      <span class="footer-tip">
        <el-icon><InfoFilled /></el-icon>
        变量名的新增和删除、说明的修改会同步到本项目的其他环境。变量值只在当前环境生效。
      </span>


    <el-dialog
      v-model="formOpen"
      :title="formMode === 'create' ? '新增变量' : '编辑变量'"
      width="min(520px,94vw)" append-to-body :close-on-click-modal="false"
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="84px">
        <el-form-item label="Key" prop="key">
          <el-input v-model="formKeyProxy" :disabled="formMode === 'edit'" placeholder="大写英文/下划线，例如 API_HOST" />
          <div class="form-hint">输入自动转大写；字母/数字/下划线，开头不能是数字；Key 创建后不可修改</div>
        </el-form-item>
        <el-form-item label="说明" prop="description">
          <el-input v-model="form.description" placeholder="例如：接口域名" />
        </el-form-item>
        <el-form-item label="变量值" prop="value">
          <el-input v-if="sensitiveKey(form.key,form.value)" v-model="form.value" type="password" show-password autocomplete="off"/>
          <el-input v-else v-model="form.value" type="textarea" :rows="3" placeholder="例如 https://api.example.com" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="formOpen = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="onSubmit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="bulkOpen"
      title="批量新增变量" width="min(640px,94vw)" append-to-body :close-on-click-modal="false"
    >
      <div class="bulk-hint">
        每行一条。支持：<br>
        <code>KEY=VALUE</code> · <code>KEY=VALUE # 注释</code> · <code>KEY="含 = 号的 value"</code>
      </div>
      <el-input v-model="bulkText" type="textarea" :rows="12" placeholder="API_HOST=https://api.dev # 接口域名
DB_URL=postgres://x" />
      <template #footer>
        <el-button @click="bulkOpen = false">取消</el-button>
        <el-button type="primary" :loading="bulkSaving" @click="onBulkSubmit">解析并新增</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { sensitiveKey } from './variablePrivacy.js'
import { useCompactTable } from '../../composables/useCompactTable.js'
import { envVarApi } from '../../api/environment.js'
import { Search, Refresh, Plus, Files, InfoFilled, Edit, Delete } from '@element-plus/icons-vue'

const props = defineProps({
  projectId: { type: String, required: true },
  env: { type: Object, default: null },
})
const emit = defineEmits(['updated'])
const error = ref('')

const envKey = computed(() => props.env?.key || '')
const { container, compact } = useCompactTable(630)
const list = ref([])
function displayValue(row) {
  if (!row.value) return '（空）'
  return sensitiveKey(row.key, row.value) ? '••••••••' : row.value
}
const loading = ref(false)
const filterText = ref('')

async function refresh() {
  if (!props.projectId || !envKey.value) return
  loading.value = true
  try {
    const r = await envVarApi.list(props.projectId, envKey.value)
    if (!r.ok) throw new Error(r.message)
    list.value = r.data
    error.value = ''
  } catch(e) {
    list.value=[]
    error.value=e.message || '变量加载失败'
  } finally { loading.value = false }
}

async function onReload() {
  await refresh()
  if (!error.value) emit('updated')
}

watch(() => [props.projectId, envKey.value], refresh, { immediate: true })

const filtered = computed(() => {
  if (!filterText.value) return list.value
  const q = filterText.value.toLowerCase()
  return list.value.filter(v =>
    v.key.toLowerCase().includes(q) ||
    (v.description || '').toLowerCase().includes(q)
  )
})

const formOpen = ref(false)
const formMode = ref('create')
const formRef = ref()
const saving = ref(false)
const form = reactive({ key: '', description: '', value: '' })

/** form.key 的代理：输入即转大写（不区分大小写提交） */
const formKeyProxy = computed({
  get: () => form.key,
  set: (v) => { form.key = (v || '').toUpperCase() },
})

const rules = {
  key: [
    { required: true, message: '请输入 Key', trigger: 'blur' },
    { pattern: /^[A-Z_][A-Z0-9_]*$/, message: '须以字母/下划线开头，仅含字母数字下划线', trigger: 'blur' },
  ],
}

function openCreate() {
  formMode.value = 'create'
  Object.assign(form, { key: '', description: '', value: '' })
  formOpen.value = true
}
function openEdit(row) {
  formMode.value = 'edit'
  Object.assign(form, { key: row.key, description: row.description, value: row.value })
  formOpen.value = true
}

async function onSubmit() {
  await formRef.value.validate()
  saving.value = true
  try {
    let r
    if (formMode.value === 'create') {
      r = await envVarApi.create(props.projectId, envKey.value, { ...form })
    } else {
      r = await envVarApi.update(props.projectId, envKey.value, form.key, {
        description: form.description, value: form.value,
      })
    }
    if (r.ok) {
      ElMessage.success(formMode.value === 'create' ? '新增成功' : '更新成功')
      formOpen.value = false
      list.value = r.data
      emit('updated')
    } else {
      ElMessage.error(r.message)
    }
  } catch(e) { ElMessage.error(e.message || '保存失败') }
  finally { saving.value = false }
}

async function onDelete(row) {
  try {
    await ElMessageBox.confirm(
      `确认删除变量「${row.key}」？将从该项目下所有环境同步移除。`,
      '删除确认', { type: 'warning' }
    )
  } catch { return }
  const r = await envVarApi.remove(props.projectId, envKey.value, row.key)
  if (r.ok) {
    ElMessage.success('删除成功')
    list.value = r.data
    emit('updated')
  } else {
    ElMessage.error(r.message)
  }
}

const bulkOpen = ref(false)
const bulkSaving = ref(false)
const bulkText = ref('')

function openBulk() { bulkText.value = ''; bulkOpen.value = true }

function parseBulk(text) {
  const items = []
  const errors = []
  const lines = text.split(/\r?\n/)
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim()
    if (!line) continue
    let body = line
    let hashIdx = -1
    let inStr = false
    for (let k = 0; k < body.length; k++) {
      const ch = body[k]
      if (ch === '"' || ch === "'") inStr = !inStr
      else if (ch === '#' && !inStr) { hashIdx = k; break }
    }
    let description = ''
    if (hashIdx >= 0) {
      description = body.slice(hashIdx + 1).trim()
      body = body.slice(0, hashIdx).trim()
    }
    const eq = body.indexOf('=')
    if (eq <= 0) { errors.push(`第 ${i + 1} 行：缺少 = 或 Key 为空：${line}`); continue }
    let key = body.slice(0, eq).trim().toUpperCase()  // 批量也统一大写
    let val = body.slice(eq + 1).trim()
    if ((val.startsWith('"') && val.endsWith('"') && val.length >= 2) ||
        (val.startsWith("'") && val.endsWith("'") && val.length >= 2)) {
      val = val.slice(1, -1)
    }
    if (!/^[A-Z_][A-Z0-9_]*$/.test(key)) {
      errors.push(`第 ${i + 1} 行：Key 非法（${key}）`); continue
    }
    items.push({ key, description, value: val })
  }
  return { items, errors }
}

async function onBulkSubmit() {
  const { items, errors } = parseBulk(bulkText.value)
  if (!items.length) { ElMessage.error(errors[0] || '请填写至少一个变量'); return }
  if (errors.length) { ElMessage.warning(`解析遇到 ${errors.length} 个问题：${errors[0]}`); return }
  bulkSaving.value = true
  try {
    const r = await envVarApi.bulk(props.projectId, envKey.value, items)
    if (r.ok) {
      ElMessage.success(`批量新增 ${items.length} 个变量成功`)
      bulkOpen.value = false
      list.value = r.data
      emit('updated')
    } else {
      ElMessage.error(r.message)
    }
  } catch(e) { ElMessage.error(e.message || '导入失败') }
  finally { bulkSaving.value = false }
}
</script>

<style scoped>
.variables { min-width:0; }
h2 { font-size:16px; margin-right:6px; }
small { color:var(--color-text-2);font-size:12px;font-weight:400; }
.bar .el-button {margin-left:0}
.bar { flex-wrap:wrap; display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
.bar .grow { flex: 1; }
.k { font-family: 'JetBrains Mono', Consolas, monospace; color: var(--color-primary); background: var(--color-primary-soft); padding: 1px 6px; border-radius: 3px; font-size: 12px; }
.muted { color: var(--color-text-3); font-size: 12px; }
.val { font-family: 'JetBrains Mono', Consolas, monospace; word-break: break-all; }
.footer-tip { margin-top:12px; display: inline-flex; align-items: center; gap: 4px; color: var(--color-text-3); font-size: 12px; margin-right: 12px; }
.form-hint { font-size: 12px; color: var(--color-text-3); margin-top: 2px; }
.bulk-hint { font-size: 13px; color: var(--color-text-2); margin-bottom: 8px; line-height: 1.6; }
.bulk-hint code { background: var(--bg-elev-2); padding: 1px 6px; border-radius: 3px; color: var(--color-primary); font-size: 12px; }

/* 操作列：与动态函数管理页表格操作列一致（左对齐小号按钮组） */
.row-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
}
.row-actions .el-button { margin:0; }
.k,.muted { overflow-wrap:anywhere; }
</style>
