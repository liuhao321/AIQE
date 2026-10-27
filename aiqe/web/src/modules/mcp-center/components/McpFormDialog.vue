<template>
  <el-dialog
    v-model="visible"
    class="mcp-dialog"
    width="680px"
    align-center
    :show-close="false"
    :close-on-click-modal="false"
    @closed="onClosed"
  >
    <!-- 弹窗头部：标题 + 副标题 + 关闭 -->
    <template #header>
      <div class="dlg-head">
        <div class="dlg-head-text">
          <div class="dlg-title">{{ dialogTitle }}</div>
          <div class="dlg-sub">{{ dialogSubtitle }}</div>
        </div>
        <button type="button" class="dlg-close" title="关闭" @click="closeDialog">
          <el-icon><Close /></el-icon>
        </button>
      </div>
    </template>

    <div v-loading="detailLoading" class="mcp-body">
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top" class="mcp-form">
        <!-- 录入方式：仅新增（后端保存接口只接受表单字段） -->
        <div v-if="isCreate" class="mode-row">
          <span class="mode-label">录入方式</span>
          <div class="segmented">
            <button
              type="button"
              :class="{ active: inputMode === 'form' }"
              @click="inputMode = 'form'"
            >表单</button>
            <button
              type="button"
              :class="{ active: inputMode === 'json' }"
              @click="inputMode = 'json'"
            >JSON</button>
          </div>
          <span class="mode-hint">{{ modeHint }}</span>
        </div>

        <!-- 名称（三种模式都要，作为配置文件名） -->
        <el-form-item label="MCP 名称" prop="name" required>
          <el-input
            v-model="form.name"
            :disabled="isView"
            placeholder="例如：example-server"
            maxlength="100"
            show-word-limit
          />
          <div class="form-tip">{{ nameTip }}</div>
        </el-form-item>

        <!-- 表单模式 -->
        <template v-if="!isJsonMode">
          <el-form-item label="类型" prop="type">
            <el-select v-model="form.type" :disabled="isView" style="width: 100%;">
              <el-option label="命令（command）" value="command" />
              <el-option label="HTTP（http）" value="http" />
            </el-select>
            <div v-if="unknownType" class="form-tip warn-tip">
              该 MCP 配置里既没有 command 也没有 url，保存时需要补充启动命令或服务地址
            </div>
          </el-form-item>

          <el-form-item :label="form.type === 'http' ? '服务地址' : '启动命令'" prop="command">
            <el-input
              v-model="form.command"
              :disabled="isView"
              :placeholder="form.type === 'http'
                ? '例如：http://127.0.0.1:3000/mcp'
                : '例如：npx -y mcp-server-example'"
            />
            <div class="form-tip">
              {{ form.type === 'http'
                ? '写入配置的 url 字段'
                : '按空白拆分：第一个是 command，其余作为 args（例：npx -y mcp-server-example）' }}
            </div>
          </el-form-item>

          <el-form-item :label="form.type === 'http' ? '请求头' : '环境变量'">
            <div class="kv-editor">
              <div v-for="(row, idx) in envRows" :key="idx" class="kv-row">
                <el-input v-model="row.key" :disabled="isView" placeholder="键（名）" class="kv-key" />
                <el-input v-model="row.value" :disabled="isView" placeholder="值" class="kv-value" />
                <el-button v-if="!isView" :icon="Delete" circle @click="removeEnvRow(idx)" />
              </div>
              <button v-if="!isView" type="button" class="add-kv" @click="addEnvRow">
                <el-icon><Plus /></el-icon>
                添加一项
              </button>
            </div>
            <div class="form-tip">
              {{ form.type === 'http'
                ? '写入配置的 headers 字段（键值对）'
                : '写入配置的 env 字段（键值对）' }}
            </div>
          </el-form-item>

          <el-form-item label="说明" prop="description">
            <el-input
              v-model="form.description"
              :disabled="isView"
              type="textarea"
              :rows="3"
              :placeholder="isView ? '（无说明）' : '用一句话说明这个 MCP 做什么'"
              maxlength="500"
              show-word-limit
            />
          </el-form-item>
        </template>

        <!-- JSON 模式（仅新增） -->
        <template v-else>
          <el-form-item label="配置 JSON">
            <el-input
              v-model="jsonText"
              type="textarea"
              :rows="14"
              class="json-input"
              spellcheck="false"
              @blur="syncNameFromJson"
            />
            <div class="form-tip">
              必须是合法 JSON，且包含 <code class="mono">mcpServers</code>（只允许一个服务）
            </div>
          </el-form-item>
        </template>
      </el-form>

      <!-- 原始 JSON：编辑 / 查看模式展示（默认收起，查看模式默认展开） -->
      <div v-if="!isCreate" class="raw-block">
        <div class="raw-head" @click="rawCollapsed = !rawCollapsed">
          <el-icon><Tickets /></el-icon>
          <span>JSON 原文（磁盘上的内容）</span>
          <span class="grow" />
          <el-icon class="fold-arrow" :class="{ collapsed: rawCollapsed }"><ArrowDown /></el-icon>
        </div>
        <pre v-show="!rawCollapsed" class="raw-content mono">{{ rawContent || '（空文件）' }}</pre>
      </div>
    </div>

    <template #footer>
      <div class="dlg-footer">
        <el-button @click="closeDialog">{{ isView ? '关闭' : '取消' }}</el-button>
        <el-button v-if="isView" type="primary" @click="emit('edit-request')">编辑</el-button>
        <el-button v-if="!isView" type="primary" :loading="saving" @click="onSubmit">
          {{ isCreate ? '创建' : '保存' }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Delete, Plus, Tickets, ArrowDown, Close } from '@element-plus/icons-vue'
import { mcpApi, MCP_JSON_EXAMPLE } from '../../../api/mcp.js'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  /** 弹窗模式：create=新增 / edit=编辑 / view=查看（只读） */
  mode: { type: String, default: 'create' },
  /** 当前项目 id（所有接口都要带） */
  projectId: { type: String, default: '' },
  /** 正在查看 / 编辑的 MCP（列表行对象，至少要有 name） */
  mcp: { type: Object, default: null }
})

const emit = defineEmits(['update:modelValue', 'saved', 'edit-request'])

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v)
})

const formRef = ref(null)
const saving = ref(false)
const detailLoading = ref(false)

// 录入方式：form = 表单 / json = JSON 文本（仅新增模式）
const inputMode = ref('form')
// JSON 模式下的配置文本
const jsonText = ref(MCP_JSON_EXAMPLE)
// 键值对编辑器（环境变量 / 请求头）
const envRows = ref([])
// 原始 JSON 文本（编辑 / 查看模式展示）
const rawContent = ref('')
const rawCollapsed = ref(true)
// 详情里既没有 command 也没有 url（类型 unknown）→ 提示用户补全
const unknownType = ref(false)

// 表单用 reactive：模板里一律写 form.xxx（不要写 form.value.xxx）
const form = reactive({
  name: '',
  type: 'command',
  command: '',
  description: ''
})

const rules = {
  name: [
    { required: true, message: '请输入 MCP 名称', trigger: 'blur' },
    { max: 100, message: '不能超过 100 字符', trigger: 'blur' }
  ]
}

const isCreate = computed(() => props.mode === 'create')
const isView = computed(() => props.mode === 'view')
const isJsonMode = computed(() => isCreate.value && inputMode.value === 'json')

const dialogTitle = computed(() => {
  if (props.mode === 'edit') return '编辑 MCP'
  if (props.mode === 'view') return '查看 MCP'
  return '新增 MCP'
})

const dialogSubtitle = computed(() => {
  const name = props.mcp?.name
  if (props.mode === 'edit') return `修改 .aiqe/mcp/${name}.json 的配置`
  if (props.mode === 'view') return `查看 .aiqe/mcp/${name}.json 的配置`
  return '在 .aiqe/mcp 下新建一个 MCP 配置文件'
})

const modeHint = computed(() => (
  inputMode.value === 'form'
    ? '按字段填写，后端自动组装成标准 mcp.json 格式'
    : '直接填写完整 JSON（mcpServers 结构），保存时按「名称」重新规范服务名'
))

const nameTip = computed(() => {
  if (isCreate.value) return '作为配置文件名创建于 .aiqe/mcp/ 下（自动补 .json）'
  if (props.mode === 'edit') return '改名会同步改配置文件名（.aiqe/mcp/<名称>.json）'
  return '配置文件名（.aiqe/mcp/<名称>.json）'
})

// ---------- 打开 / 关闭 ----------

watch(
  () => [props.modelValue, props.mode, props.mcp?.name],
  () => {
    if (!props.modelValue) return
    if (isCreate.value) resetForCreate()
    else loadDetail()
  }
)

function resetForCreate() {
  Object.assign(form, { name: '', type: 'command', command: '', description: '' })
  inputMode.value = 'form'
  jsonText.value = MCP_JSON_EXAMPLE
  envRows.value = []
  rawContent.value = ''
  rawCollapsed.value = true
  unknownType.value = false
  formRef.value?.clearValidate()
}

/** 编辑 / 查看：拉详情回显 */
async function loadDetail() {
  const name = props.mcp?.name
  if (!name || !props.projectId) return
  detailLoading.value = true
  try {
    const data = await mcpApi.find(props.projectId, name)
    form.name = data.name || ''
    form.type = data.type === 'http' ? 'http' : 'command'
    form.command = data.command || ''
    form.description = data.description || ''
    envRows.value = Object.entries(data.params || {}).map(([key, value]) => ({ key, value }))
    rawContent.value = data.content || ''
    unknownType.value = data.type !== 'command' && data.type !== 'http'
    // 查看模式默认展开 JSON 原文，编辑模式默认收起
    rawCollapsed.value = !isView.value
    formRef.value?.clearValidate()
  } catch (e) {
    ElMessage.error(e.message || '读取 MCP 配置失败')
  } finally {
    detailLoading.value = false
  }
}

function closeDialog() {
  emit('update:modelValue', false)
}

function onClosed() {
  formRef.value?.clearValidate()
}

// ---------- 键值对 ----------

function addEnvRow() {
  envRows.value.push({ key: '', value: '' })
}

function removeEnvRow(idx) {
  envRows.value.splice(idx, 1)
}

/** 键值对数组 → 对象（忽略空键；空值保留为 ''） */
function collectPairs() {
  const out = {}
  for (const row of envRows.value) {
    const k = (row.key || '').trim()
    if (!k) continue
    out[k] = row.value == null ? '' : String(row.value)
  }
  return out
}

/** JSON 模式下，名称为空时尝试从 JSON 的 mcpServers key 里提取 */
function syncNameFromJson() {
  if (form.name.trim()) return
  try {
    const data = JSON.parse(jsonText.value)
    const servers = data?.mcpServers
    if (servers && typeof servers === 'object') {
      const keys = Object.keys(servers)
      if (keys.length === 1) form.name = keys[0]
    }
  } catch {
    // JSON 还没写完，忽略
  }
}

/** 提交前的 JSON 模式本地校验（后端还会再校验一遍） */
function validateJsonMode() {
  let data
  try {
    data = JSON.parse(jsonText.value)
  } catch {
    ElMessage.error('JSON 格式错误，请检查')
    return false
  }
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    ElMessage.error('JSON 根节点必须是对象')
    return false
  }
  const servers = data.mcpServers
  if (!servers || typeof servers !== 'object' || Array.isArray(servers) || !Object.keys(servers).length) {
    if (!data.command && !data.url) {
      ElMessage.error('JSON 里需要 mcpServers（或 command / url）')
      return false
    }
  } else if (Object.keys(servers).length > 1) {
    ElMessage.error('一个 MCP 配置文件只能包含一个服务')
    return false
  }
  return true
}

// ---------- 提交 ----------

async function onSubmit() {
  if (!props.projectId) {
    ElMessage.error('请先选择当前项目')
    return
  }
  try { await formRef.value.validate() } catch { return }

  if (isCreate.value) {
    if (inputMode.value === 'json' && !validateJsonMode()) return
    if (inputMode.value === 'form' && !form.command.trim()) {
      ElMessage.error(form.type === 'http' ? '请填写 MCP 地址' : '请填写启动命令')
      return
    }
    const payload = inputMode.value === 'json'
      ? { name: form.name.trim(), mode: 'json', content: jsonText.value }
      : {
          name: form.name.trim(),
          mode: 'form',
          type: form.type,
          command: form.command.trim(),
          env: collectPairs(),
          description: form.description.trim()
        }
    saving.value = true
    try {
      const r = await mcpApi.add(props.projectId, payload)
      if (!r.ok) {
        ElMessage.error(r.message || '创建失败')
        return
      }
      ElMessage.success('已创建')
      emit('saved')
      closeDialog()
    } catch (e) {
      ElMessage.error(e.message || '创建失败')
    } finally {
      saving.value = false
    }
    return
  }

  // 编辑：原名作为路径参数（改名由后端写新文件 + 删旧文件）
  const oldName = props.mcp?.name || form.name
  if (!form.command.trim()) {
    ElMessage.error(form.type === 'http' ? '请填写 MCP 地址' : '请填写启动命令')
    return
  }
  saving.value = true
  try {
    const r = await mcpApi.update(props.projectId, oldName, {
      name: form.name.trim(),
      type: form.type,
      command: form.command.trim(),
      params: collectPairs(),
      description: form.description.trim()
    })
    if (!r.ok) {
      ElMessage.error(r.message || '保存失败')
      return
    }
    ElMessage.success('已保存')
    emit('saved')
    closeDialog()
  } catch (e) {
    ElMessage.error(e.message || '保存失败')
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
/* ===== 弹窗容器（Teleport 到 body，需用 :global 限定 .mcp-dialog） ===== */
:global(.el-dialog.mcp-dialog) {
  --el-dialog-padding-primary: 0px;
  --el-dialog-border-radius: 16px;
  overflow: hidden;
}
:global(.el-dialog.mcp-dialog .el-dialog__header) {
  padding: 20px 24px 12px;
}
:global(.el-dialog.mcp-dialog .el-dialog__body) {
  padding: 4px 24px 20px;
  max-height: 70vh;
  overflow-y: auto;
}
:global(.el-dialog.mcp-dialog .el-dialog__footer) {
  padding: 14px 24px;
  background: var(--bg-surface-2);
  border-top: 1px solid var(--color-border);
}
/* 注意：:global() 必须包住整条选择器 —— 若写成 "html[data-theme=light] :global(...)"，
   Vue 的 scoped 编译器会把前缀丢掉，浅色样式会泄漏到深色主题 */
:global(html[data-theme="light"] .el-dialog.mcp-dialog .el-dialog__footer) {
  background: #fafafa;
}

/* ===== 头部 ===== */
.dlg-head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}
.dlg-head-text { flex: 1; min-width: 0; }
.dlg-title {
  font-size: 18px;
  font-weight: 600;
  color: var(--color-text);
  line-height: 1.3;
}
.dlg-sub {
  font-size: 12.5px;
  color: var(--color-text-3);
  margin-top: 4px;
}
.dlg-close {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  margin: -4px -6px 0 0;
  border-radius: 6px;
  color: var(--color-text-3);
  font-size: 16px;
  transition: background 0.2s, color 0.2s;
}
.dlg-close:hover {
  background: var(--bg-hover);
  color: var(--color-text);
}

/* ===== 录入方式（分段控件） ===== */
.mode-row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 18px;
}
.mode-label {
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-2);
  white-space: nowrap;
}
.segmented {
  display: inline-flex;
  padding: 3px;
  border-radius: 8px;
  background: var(--bg-surface-2);
  border: 1px solid var(--color-border);
}
.segmented button {
  padding: 5px 16px;
  border: none;
  border-radius: 6px;
  background: transparent;
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-3);
  transition: background 0.2s, color 0.2s, box-shadow 0.2s;
}
.segmented button:hover { color: var(--color-text); }
.segmented button.active {
  background: var(--bg-surface);
  color: var(--color-text);
  box-shadow: var(--shadow-sm);
}
html[data-theme="light"] .segmented { background: #f1f5f9; border-color: rgba(15, 30, 60, 0.08); }
html[data-theme="light"] .segmented button.active { background: #ffffff; }
.mode-hint {
  font-size: 12.5px;
  color: var(--color-text-3);
}

/* ===== 表单 ===== */
.mcp-body { min-height: 60px; }
.mcp-form :deep(.el-form-item) { margin-bottom: 18px; }
.mcp-form :deep(.el-form-item__label) {
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-2);
  padding-bottom: 6px;
  line-height: 1.4;
}
.mcp-form :deep(.el-form-item__label::before) { font-size: 14px; }

/* 辅助说明文字（每个字段下方） */
.form-tip {
  width: 100%;
  font-size: 12px;
  color: var(--color-text-3);
  margin-top: 6px;
  line-height: 1.5;
}
.form-tip code { color: var(--color-primary); }
.warn-tip { color: var(--el-color-warning); }

/* ===== 键值对编辑器 ===== */
.kv-editor {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.kv-row { display: flex; align-items: center; gap: 8px; }
.kv-key { width: 200px; flex-shrink: 0; }
.kv-value { flex: 1; min-width: 0; }

/* 虚线「添加一项」按钮 */
.add-kv {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  padding: 9px;
  border: 1px dashed var(--color-border-glow);
  border-radius: 8px;
  background: var(--bg-surface-2);
  color: var(--color-text-3);
  font-size: 13px;
  transition: border-color 0.2s, color 0.2s, background 0.2s;
}
.add-kv:hover {
  border-color: var(--color-primary);
  color: var(--color-text);
  background: var(--bg-hover);
}
html[data-theme="light"] .add-kv {
  background: #f8fafc;
  border-color: rgba(15, 30, 60, 0.18);
}

/* ===== JSON 文本框 ===== */
.json-input :deep(textarea) {
  font-family: var(--font-mono);
  font-size: 13px;
  line-height: 1.6;
}

/* ===== 原始 JSON 块 ===== */
.raw-block {
  margin-top: 4px;
  border: 1px solid var(--color-border);
  border-radius: 10px;
  overflow: hidden;
}
.raw-head {
  display: flex; align-items: center; gap: 8px;
  padding: 10px 14px;
  font-size: 12.5px; font-weight: 600;
  color: var(--color-text);
  background: var(--bg-surface-2);
  cursor: pointer; user-select: none;
}
.raw-head .el-icon { color: var(--color-primary); }
.raw-head .grow { flex: 1; }
.raw-head .fold-arrow {
  color: var(--color-text-3);
  transition: transform 150ms;
}
.raw-head .fold-arrow.collapsed { transform: rotate(-90deg); }

.raw-content {
  margin: 0;
  padding: 12px 14px;
  max-height: 240px;
  overflow: auto;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--color-text);
  background: var(--bg-surface);
  white-space: pre-wrap;
  word-break: break-word;
}

/* ===== 底部按钮 ===== */
.dlg-footer {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 10px;
}
</style>
