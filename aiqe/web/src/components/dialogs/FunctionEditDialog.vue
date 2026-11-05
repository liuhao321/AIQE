<template>
  <el-dialog
    :model-value="modelValue"
    @update:model-value="$emit('update:modelValue', $event)"
    :title="mode === 'create' ? '新增动态函数' : '编辑动态函数'"
    width="980px" top="4vh" :close-on-click-modal="false"
    class="func-edit-dialog"
    @open="onOpen"
  >
    <!-- ============ 基本信息（始终可见） ============ -->
    <div class="base-info">
      <div class="block-title base-title">
        <el-icon><Document /></el-icon>
        <span>基本信息</span>
      </div>
      <el-form ref="baseFormRef" :model="form" :rules="baseRules" label-position="top">
        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="函数代码" prop="code">
              <el-input v-model="form.code" :disabled="mode === 'edit'" placeholder="仅英文/数字/下划线" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="函数类型" prop="type">
              <el-select v-model="form.type" filterable allow-create placeholder="选择或输入新类型" style="width: 100%">
                <el-option v-for="t in typeList" :key="t.name" :label="t.name" :value="t.name" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="函数名称" prop="name">
              <el-input v-model="form.name" placeholder="例如 生成手机号" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="函数说明" prop="description">
          <el-input v-model="form.description" type="textarea" :rows="2" placeholder="描述该函数的用途" />
        </el-form-item>
      </el-form>
    </div>

    <el-tabs v-model="activeTab" class="func-tabs">
      <!-- ============ 输入参数 ============ -->
      <el-tab-pane label="输入参数" name="inputs">
        <div class="block-title">
          <el-icon><List /></el-icon>
          <span>输入参数（testValue 会在「测试」Tab 自动带入）</span>
          <div class="grow" />
          <el-button size="small" :icon="Plus" @click="addParam">新增参数</el-button>
        </div>

        <el-table :data="form.inputs" border stripe>
          <el-table-column label="#" width="50">
            <template #default="{ $index }">{{ $index + 1 }}</template>
          </el-table-column>
          <el-table-column label="参数代码" width="160">
            <template #default="{ row }">
              <el-input v-model="row.code" size="small" placeholder="camelCase / snake_case" />
            </template>
          </el-table-column>
          <el-table-column label="名称" width="130">
            <template #default="{ row }">
              <el-input v-model="row.name" size="small" />
            </template>
          </el-table-column>
          <el-table-column label="类型" width="110">
            <template #default="{ row }">
              <el-select v-model="row.type" size="small" style="width: 100%">
                <el-option label="string" value="string" />
                <el-option label="number" value="number" />
                <el-option label="boolean" value="boolean" />
                <el-option label="object" value="object" />
                <el-option label="array" value="array" />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="必填" width="70">
            <template #default="{ row }">
              <el-switch v-model="row.required" />
            </template>
          </el-table-column>
          <!-- 测试值：直接填写，常量或 {{环境变量名}} 模板，执行时按所选环境渲染 -->
          <el-table-column label="测试值" min-width="200">
            <template #default="{ row }">
              <el-input
                v-model="row.testValue"
                size="small"
                placeholder="常量或 {{环境变量名}}"
              />
            </template>
          </el-table-column>
          <el-table-column label="默认值" width="130">
            <template #default="{ row }">
              <el-input v-model="row.default" size="small" placeholder="可空" />
            </template>
          </el-table-column>
          <el-table-column label="说明" min-width="160">
            <template #default="{ row }">
              <el-input v-model="row.description" size="small" />
            </template>
          </el-table-column>
          <el-table-column label="操作" width="80" fixed="right">
            <template #default="{ $index }">
              <el-button size="small" link type="danger" :icon="Delete" @click="form.inputs.splice($index, 1)">移除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- ============ 代码体 ============ -->
      <el-tab-pane label="代码体" name="code">
        <div class="code-toolbar">
          <div class="segmented">
            <button
              type="button"
              :class="{ active: codeMode === 'edit' }"
              @click="codeMode = 'edit'"
            >编辑</button>
            <button
              type="button"
              :class="{ active: codeMode === 'preview' }"
              @click="codeMode = 'preview'"
            >预览</button>
          </div>
          <el-button size="small" :icon="MagicStick" @click="fillExampleCode" plain>示例代码</el-button>
          <span class="hint">点击填入示例函数（可在此基础上修改）</span>
          <div class="grow" />
          <el-select v-model="form.language" size="small" style="width: 120px">
            <el-option label="Python" value="python" />
            <el-option label="JavaScript" value="javascript" />
          </el-select>
        </div>
        <!-- 编辑模式：所见即所得的普通文本域，输入什么直接显示什么 -->
        <div v-if="codeMode === 'edit'" class="code-area">
          <textarea
            ref="editorEl"
            v-model="form.codeBody"
            class="code-textarea"
            wrap="off"
            spellcheck="false"
            autocomplete="off"
            placeholder="# 在此写入 execute 函数体&#10;return {}"
          />
        </div>
        <!-- 预览模式：与编辑层共用同一份高亮 HTML，保证样式一致 -->
        <div v-else class="code-area">
          <pre v-if="form.codeBody" class="code-pre"><code class="hljs" :class="langClass" v-html="highlightedHtml"></code></pre>
          <div v-else class="code-empty">（暂无代码，点击「编辑」开始填写，或点「示例代码」填入模板）</div>
        </div>
      </el-tab-pane>

      <!-- ============ 输出参数 ============ -->
      <el-tab-pane label="输出参数" name="outputs">
        <div class="block-title">
          <el-icon><DataLine /></el-icon>
          <span>声明函数返回值（便于上层节点绑定）</span>
          <div class="grow" />
          <el-button size="small" :icon="Plus" @click="addOutput">新增输出</el-button>
        </div>

        <el-table :data="form.outputs" border stripe>
          <el-table-column label="#" width="50">
            <template #default="{ $index }">{{ $index + 1 }}</template>
          </el-table-column>
          <el-table-column label="输出标识" width="200">
            <template #default="{ row }">
              <el-input v-model="row.code" size="small" />
            </template>
          </el-table-column>
          <el-table-column label="名称" width="160">
            <template #default="{ row }">
              <el-input v-model="row.name" size="small" />
            </template>
          </el-table-column>
          <el-table-column label="类型" width="140">
            <template #default="{ row }">
              <el-select v-model="row.type" size="small" style="width: 100%">
                <el-option label="string" value="string" />
                <el-option label="number" value="number" />
                <el-option label="boolean" value="boolean" />
                <el-option label="object" value="object" />
                <el-option label="array" value="array" />
                <el-option label="any" value="any" />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="说明" min-width="200">
            <template #default="{ row }">
              <el-input v-model="row.description" size="small" />
            </template>
          </el-table-column>
          <el-table-column label="操作" width="80" fixed="right">
            <template #default="{ $index }">
              <el-button size="small" link type="danger" :icon="Delete" @click="form.outputs.splice($index, 1)">移除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- ============ 测试 / 调试 ============ -->
      <el-tab-pane label="测试" name="test">
        <div class="test-bar">
          <el-select
            v-model="testEnvKey"
            placeholder="选择测试环境（不选则不注入 env vars）"
            clearable
            size="default"
            style="width: 280px"
          >
            <el-option v-for="e in envList" :key="e.key" :label="`${e.name} (${e.key})`" :value="e.key" />
          </el-select>
          <el-button type="primary" :icon="VideoPlay" :loading="testing" @click="runTest">运行测试</el-button>
          <div class="grow" />
          <el-tag v-if="testEnvKey" type="info" effect="plain">env: {{ testEnvKey }}</el-tag>
        </div>

        <el-row :gutter="16">
          <!-- 左：输入参数 + env vars（限高滚动，参数多时不拉长弹窗） -->
          <el-col :span="12" class="test-left-pane">
            <div class="block-subtitle">输入参数</div>
            <!-- 与下方环境变量表保持一致的表格布局，参数名不再被 label 宽度截断 -->
            <el-table v-if="form.inputs.length" :data="form.inputs" border size="small" class="test-params-table">
              <el-table-column label="#" width="46" align="center">
                <template #default="{ $index }">{{ $index + 1 }}</template>
              </el-table-column>
              <el-table-column label="参数名" min-width="170">
                <template #default="{ row }">
                  <code class="kv-k">{{ row.code }}</code>
                  <div class="form-hint">{{ row.name || row.code }} · {{ row.required ? '必填' : '选填' }}{{ row.type ? ' · ' + row.type : '' }}</div>
                </template>
              </el-table-column>
              <el-table-column label="测试值" min-width="240">
                <template #default="{ row }">
                  <el-input
                    v-if="row.type === 'string' || row.type === 'object' || row.type === 'array'"
                    v-model="testParams[row.code]"
                    :type="row.type === 'string' ? 'text' : 'textarea'"
                    :rows="row.type === 'string' ? 1 : 3"
                    :placeholder="paramPlaceholder(row)"
                    size="small"
                  />
                  <el-input-number
                    v-else-if="row.type === 'number'"
                    v-model="testParams[row.code]"
                    :placeholder="paramPlaceholder(row)"
                    size="small"
                    style="width: 100%"
                    :controls="false"
                  />
                  <el-switch
                    v-else-if="row.type === 'boolean'"
                    v-model="testParams[row.code]"
                  />
                  <span v-else class="muted">未知类型：{{ row.type }}</span>
                </template>
              </el-table-column>
            </el-table>
            <div v-else class="muted-block">未配置任何参数</div>

            <div v-if="lastResult && lastResult.envVars && Object.keys(lastResult.envVars).length" class="envvars-block">
              <div class="block-subtitle">环境变量（已注入 _context）</div>
              <el-table :data="envVarRows" border size="small" class="envvars-table">
                <el-table-column label="#" width="46" align="center">
                  <template #default="{ $index }">{{ $index + 1 }}</template>
                </el-table-column>
                <el-table-column label="变量名" width="200">
                  <template #default="{ row }"><code class="kv-k">{{ row.key }}</code></template>
                </el-table-column>
                <el-table-column label="值（敏感项已脱敏）">
                  <template #default="{ row }"><code class="kv-v">{{ row.value }}</code></template>
                </el-table-column>
              </el-table>
            </div>

            <!-- 渲染后的入参（替换了 {{VAR}} 之后） -->
            <div v-if="lastResult && lastResult.renderedParams && Object.keys(lastResult.renderedParams).length" class="rendered-block">
              <div class="block-subtitle">
                <el-icon><Promotion /></el-icon>
                入参渲染结果（{{VAR}} → 实际值）
              </div>
              <el-table :data="renderedParamRows" border size="small" class="rendered-table">
                <el-table-column label="参数" width="160">
                  <template #default="{ row }"><code class="kv-k">{{ row.key }}</code></template>
                </el-table-column>
                <el-table-column label="原始值" min-width="120">
                  <template #default="{ row }"><code class="kv-v">{{ row.raw }}</code></template>
                </el-table-column>
                <el-table-column label="渲染后" min-width="120">
                  <template #default="{ row }"><code class="kv-v kv-rendered">{{ row.rendered }}</code></template>
                </el-table-column>
              </el-table>
            </div>
          </el-col>

          <!-- 右：执行结果 + 调试控制台 -->
          <el-col :span="12">
            <div class="block-subtitle">执行结果</div>
            <el-card v-if="lastResult" class="result-card" :class="{ 'is-ok': lastResult.ok, 'is-fail': !lastResult.ok }">
              <div class="result-meta">
                <el-tag v-if="lastResult.ok" type="success" size="small">执行成功</el-tag>
                <el-tag v-else type="danger" size="small">执行失败</el-tag>
                <el-tag v-if="lastResult.timedOut" type="warning" size="small">超时</el-tag>
                <span class="grow" />
                <span class="muted">{{ formatTime(Date.now()) }}</span>
              </div>
              <pre v-if="lastResult.error" class="result-error">⚠ {{ lastResult.error }}</pre>
              <pre v-if="lastResult.ok" class="result-json">{{ formatResult(lastResult.result) }}</pre>
            </el-card>
            <el-empty v-else description="点击「运行测试」执行函数" :image-size="60" />

            <!-- 调试控制台 -->
            <div v-if="lastResult && (lastResult.stderr || lastResult.stdout)" class="debug-console">
              <div class="debug-title">
                <el-icon><Monitor /></el-icon>
                <span>调试控制台</span>
              </div>
              <el-tabs v-model="debugTab" class="debug-tabs">
                <el-tab-pane label="stderr" name="stderr">
                  <pre v-if="lastResult.stderr" class="console-pane console-stderr">{{ lastResult.stderr }}</pre>
                  <div v-else class="muted-block">无</div>
                </el-tab-pane>
                <el-tab-pane label="stdout" name="stdout">
                  <pre v-if="lastResult.stdout" class="console-pane console-stdout">{{ lastResult.stdout }}</pre>
                  <div v-else class="muted-block">无</div>
                </el-tab-pane>
              </el-tabs>
            </div>
          </el-col>
        </el-row>
      </el-tab-pane>
    </el-tabs>

    <template #footer>
      <div class="footer-bar">
        <span class="footer-hint">
          <el-icon><WarningFilled /></el-icon>
          保存前会对代码做基础安全 + 语法校验，非法内容将被拒绝
        </span>
        <el-checkbox v-model="runUnitTestOnSave" :disabled="!hasTestParams">保存时跑单测</el-checkbox>
        <el-button @click="$emit('update:modelValue', false)">取消</el-button>
        <el-button type="primary" :loading="saving" @click="onSave">保存</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import hljs from 'highlight.js/lib/core'

import python from 'highlight.js/lib/languages/python'
import javascript from 'highlight.js/lib/languages/javascript'

hljs.registerLanguage('python', python)
hljs.registerLanguage('py', python)
hljs.registerLanguage('javascript', javascript)
hljs.registerLanguage('js', javascript)

import {
  Plus, Delete, MagicStick, List, DataLine, VideoPlay, InfoFilled, WarningFilled,
  Document, Monitor, Promotion,
} from '@element-plus/icons-vue'

import { functionApi } from '../../api/function.js'
import { envApi } from '../../api/environment.js'

const props = defineProps({
  modelValue: { type: Boolean, required: true },
  projectId: { type: String, required: true },
  mode: { type: String, default: 'create' },
  record: { type: Object, default: null },
  typeList: { type: Array, default: () => [] },
})
const emit = defineEmits(['update:modelValue', 'saved'])

const activeTab = ref('inputs')
const saving = ref(false)
const testing = ref(false)
const runUnitTestOnSave = ref(true)
const codeMode = ref('edit')  // 'edit' | 'preview'
const baseFormRef = ref()
const editorEl = ref()

const form = reactive({
  code: '',
  type: '',
  name: '',
  description: '',
  enabled: true,
  language: 'python',
  inputs: [],
  outputs: [],
  codeBody: '',
})

const baseRules = {
  code: [
    { required: true, message: '请输入函数代码', trigger: 'blur' },
    { pattern: /^[A-Za-z0-9_]+$/, message: '仅允许英文/数字/下划线', trigger: 'blur' },
  ],
  type: [{ required: true, message: '请选择或输入类型', trigger: 'change' }],
  name: [{ required: true, message: '请输入函数名称', trigger: 'blur' }],
  language: [{ required: true, message: '请选择语言', trigger: 'change' }],
}

const langClass = computed(() => `language-${form.language || 'python'}`)

/** 编辑模式实时高亮 HTML（overlay 层渲染，textarea 文字透明） */
const highlightedHtml = computed(() => {
  const lang = form.language === 'javascript' ? 'javascript' : 'python'
  try {
    return hljs.highlight(form.codeBody || '', { language: lang, ignoreIllegals: true }).value + '\n'
  } catch {
    return (form.codeBody || '').replace(/&/g, '&amp;').replace(/</g, '&lt;')
  }
})

const testParams = reactive({})
const testEnvKey = ref('')  // 用户选中的测试环境
const envList = ref([])      // 项目下的环境列表
const lastResult = ref(null)
const debugTab = ref('stderr')

const hasTestParams = computed(() => {
  return form.inputs.some(p => p.testValue !== undefined && p.testValue !== null && p.testValue !== '')
})

function paramPlaceholder(p) {
  return p.description || p.name || p.code || '测试值'
}

function maskValue(key, v) {
  if (v === undefined || v === null) return ''
  const s = String(v)
  // 密码/token/secret 类关键字做脱敏
  if (/password|passwd|pwd|secret|token|key|credential/i.test(key)) {
    if (s.length <= 2) return '*'
    return s[0] + '*'.repeat(Math.min(s.length - 2, 8)) + s[s.length - 1]
  }
  return s
}

/** 环境变量表格行数据 */
const envVarRows = computed(() => {
  const vars = lastResult.value?.envVars
  if (!vars) return []
  return Object.entries(vars).map(([key, value]) => ({ key, value: maskValue(key, value) }))
})

/** 渲染后的入参（展示 {{VAR}} 替换效果） */
const renderedParamRows = computed(() => {
  const rendered = lastResult.value?.renderedParams
  if (!rendered) return []
  // 取这次请求的 testParams（保留用户输入的原始值）做对照
  return Object.entries(rendered).map(([key, val]) => {
    const userInput = testParams[key] ?? form.inputs.find(p => p.code === key)?.testValue ?? ''
    return { key, raw: userInput, rendered: val }
  })
})

function resetForm() {
  Object.assign(form, {
    code: '',
    type: '',
    name: '',
    description: '',
    enabled: true,
    language: 'python',
    inputs: [],
    outputs: [],
    codeBody: '',
  })
  Object.keys(testParams).forEach(k => delete testParams[k])
  lastResult.value = null
  activeTab.value = 'inputs'
  testEnvKey.value = ''
  codeMode.value = 'edit'
}

function _applyFn(fn) {
  const newInputs = (fn.inputs || []).map(p => ({ ...p }))
  const newOutputs = (fn.outputs || []).map(o => ({ ...o }))
  Object.assign(form, {
    code: fn.code,
    type: fn.type,
    name: fn.name,
    description: fn.description || '',
    enabled: !!fn.enabled,
    language: fn.language || 'python',
    inputs: newInputs,
    outputs: newOutputs,
    codeBody: fn.codeBody || '',
  })
  Object.keys(testParams).forEach(k => delete testParams[k])
  ;(fn.inputs || []).forEach(p => {
    testParams[p.code] = p.testValue ?? p.default ?? ''
  })
}

async function _populateFromRecord() {
  if (props.mode === 'edit' && props.record) {
    _applyFn(props.record)
    try {
      const r = await functionApi.detail(props.projectId, props.record.code, props.record.type)
      if (r && r.ok && r.data) {
        _applyFn(r.data)
      }
    } catch (e) { /* 静默 */ }
  }
}

watch(() => props.record, (rec) => { if (rec) _applyFn(rec) }, { immediate: true, deep: true })
watch(() => props.modelValue, async (open) => {
  if (open) {
    _populateFromRecord()
    await loadEnvList()
  } else {
    resetForm()
  }
})

// 组件首次挂载时（v-if=true 触发）也要加载 env 列表
onMounted(async () => {
  if (props.modelValue) {
    _populateFromRecord()
    await loadEnvList()
  }
})

async function onOpen() {
  if (props.mode === 'edit' && props.record) {
    _applyFn(props.record)
  }
  await loadEnvList()
}

async function loadEnvList() {
  if (!props.projectId) return
  try {
    const r = await envApi.list(props.projectId)
    if (r && r.ok) {
      envList.value = (r.data || []).filter(e => e.enabled)
    } else {
      envList.value = []
    }
  } catch {
    envList.value = []
  }
}

function addParam() {
  form.inputs.push({
    code: '', name: '', type: 'string', required: true,
    default: '', description: '', testValue: '',
  })
}
function addOutput() {
  form.outputs.push({ code: '', name: '', type: 'any', description: '' })
}

function fillExampleCode() {
  const ex = `def execute(**kwargs):
    """用户实现：通过 kwargs 读取入参 + 环境变量。

    - kwargs["_context"]：环境变量上下文（JSON 字符串）
    - kwargs["<param_code>"]：每个 input 参数的实际值（已按 type 转换）
    """
    import json

    # 读取环境变量
    _context_str = kwargs.get("_context", "")
    ctx = json.loads(_context_str) if _context_str else {}

    # 读取入参（如果你的输入参数代码是 prefix，下面这行就能拿到）
    # prefix = kwargs.get("prefix", "")

    # 在此写入实际逻辑，返回 dict
    return {
        "ok": True,
        "ctx_keys": list(ctx.keys()),
    }
`
  form.codeBody = ex
  ElMessage.success('已填入示例代码')
}

function formatResult(r) {
  if (r === undefined) return '(undefined)'
  if (r === null) return 'null'
  try { return JSON.stringify(r, null, 2) } catch { return String(r) }
}

function formatTime(ms) {
  const d = new Date(ms)
  const pad = (n) => String(n).padStart(2, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

function _buildExecuteBody() {
  // 每个参数的 testValue 直接传给后端：
  // - 常量原样使用
  // - {{VAR}} 形式由后端用所选环境的变量渲染
  const inputs = form.inputs.map(p => ({
    code: p.code,
    type: p.type,
    required: p.required,
    testValue: testParams[p.code] ?? p.testValue ?? p.default ?? '',
    defaultValue: p.default ?? '',
  }))
  return {
    params: {},
    inputs,
  }
}

async function runTest() {
  await baseFormRef.value.validate()
  if (!form.code || !form.type) {
    ElMessage.warning('请先填写函数代码和类型')
    return
  }
  // 解析实际使用的 envKey：用户没选时自动 fallback 到默认环境（isDefault=true）
  let envKeyToUse = testEnvKey.value || null
  if (!envKeyToUse && envList.value.length > 0) {
    const def = envList.value.find(e => e.isDefault) || envList.value[0]
    envKeyToUse = def.key
    testEnvKey.value = def.key   // 同步到下拉框
  }
  testing.value = true
  lastResult.value = null
  try {
    const r = await functionApi.execute(
      props.projectId,
      form.code,
      form.type,
      envKeyToUse,
      _buildExecuteBody()
    )
    if (r.ok) {
      lastResult.value = r.data
      // 自动聚焦有内容的输出流
      debugTab.value = r.data.stderr ? 'stderr' : (r.data.stdout ? 'stdout' : 'stderr')
      if (!r.data.ok) {
        ElMessage.error(`执行失败：${r.data.error || '未知错误'}`)
      } else {
        if (!testEnvKey.value) {
          ElMessage.success(`已自动使用默认环境「${envKeyToUse}」执行`)
        }
      }
    } else {
      ElMessage.error(r.message || '测试调用失败')
      lastResult.value = { ok: false, error: r.message, stdout: '', stderr: '' }
    }
  } catch (e) {
    lastResult.value = { ok: false, error: e?.message || String(e), stdout: '', stderr: '' }
  } finally {
    testing.value = false
  }
}

async function _unitTest() {
  // 跑一遍用 testValue 当入参，校验函数可用
  const saved = { ...testParams }
  // _unitTest 也用同样的 envKey fallback
  let envKeyToUse = testEnvKey.value || null
  if (!envKeyToUse && envList.value.length > 0) {
    const def = envList.value.find(e => e.isDefault) || envList.value[0]
    envKeyToUse = def.key
  }
  try {
    for (const p of form.inputs) {
      testParams[p.code] = p.testValue ?? p.default ?? ''
    }
    const r = await functionApi.execute(
      props.projectId,
      form.code,
      form.type,
      envKeyToUse,
      _buildExecuteBody()
    )
    return r && r.ok ? r.data : { ok: false, error: r?.message || '请求失败', stdout: '', stderr: '' }
  } finally {
    Object.assign(testParams, saved)
  }
}

async function onSave() {
  await baseFormRef.value.validate()
  saving.value = true
  try {
    // 1) 如果开启单测，先跑一遍；失败则中止保存
    if (runUnitTestOnSave.value && (form.code && form.type)) {
      try {
        ElMessage.info('正在执行单测…')
        const ut = await _unitTest()
        if (!ut.ok) {
          await ElMessageBox.alert(
            `单测失败：${ut.error || '未知错误'}\n\n请到「测试」Tab 查看详情，修复后再保存。`,
            '单测未通过',
            { type: 'warning', confirmButtonText: '我知道了' }
          )
          saving.value = false
          return
        }
      } catch (e) {
        // 网络/参数错误，不阻塞保存
      }
    }

    // 2) 真正落盘
    const body = {
      code: form.code,
      type: form.type,
      name: form.name,
      description: form.description,
      enabled: form.enabled,
      language: form.language,
      inputs: form.inputs,
      outputs: form.outputs,
      codeBody: form.codeBody,
    }
    let r
    if (props.mode === 'create') {
      r = await functionApi.create(props.projectId, body)
    } else {
      r = await functionApi.update(props.projectId, form.code, props.record?.type || form.type, body)
    }
    if (r.ok) {
      ElMessage.success(props.mode === 'create' ? '创建成功' : '更新成功')
      emit('saved', r.data)
      emit('update:modelValue', false)
    } else {
      ElMessage.error(r.message || '保存失败')
    }
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.func-tabs { min-height: 380px; }
.func-tabs :deep(.el-tabs__content) { padding-top: 8px; }

/* 弹窗整体限高一屏（top 4vh + 92vh = 96vh）：标题栏/底栏固定，中间内容区内部滚动 */
.func-edit-dialog {
  display: flex;
  flex-direction: column;
  max-height: 92vh;
  margin-bottom: 0 !important;
}
.func-edit-dialog :deep(.el-dialog__header) { flex-shrink: 0; }
.func-edit-dialog :deep(.el-dialog__body) {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}
.func-edit-dialog :deep(.el-dialog__footer) { flex-shrink: 0; }
.func-edit-dialog :deep(.el-dialog__body::-webkit-scrollbar) { width: 6px; }
.func-edit-dialog :deep(.el-dialog__body::-webkit-scrollbar-thumb) { background: var(--color-border); border-radius: 3px; }

/* 测试 TAB：左侧参数面板限高滚动，参数/环境变量增多时不把弹窗拉长 */
.test-left-pane {
  max-height: min(440px, calc(100vh - 480px));
  min-height: 240px;
  overflow-y: auto;
  padding-right: 6px;
}
.test-left-pane::-webkit-scrollbar { width: 6px; }
.test-left-pane::-webkit-scrollbar-thumb { background: var(--color-border); border-radius: 3px; }
.test-left-pane::-webkit-scrollbar-thumb:hover { background: var(--color-border-glow); }

.base-info {
  padding: 12px 14px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  margin-bottom: 12px;
  background: var(--bg-elev-1);
}
.base-title { margin-top: 0; }

.block-title {
  display: flex; align-items: center; gap: 8px;
  font-size: 14px; font-weight: 600; color: var(--color-text);
  margin: 4px 0 10px;
}
.block-title .grow { flex: 1; }
.block-subtitle {
  font-size: 13px; font-weight: 600; color: var(--color-text-2);
  margin: 6px 0 8px;
}

.form-hint { font-size: 12px; color: var(--color-text-3); margin-top: 2px; line-height: 1.5; }
.muted { color: var(--color-text-3); font-size: 12px; }
.muted-block {
  color: var(--color-text-3);
  font-size: 12px;
  padding: 12px 0;
  text-align: center;
}

.code-toolbar {
  display: flex; align-items: center; gap: 8px;
  margin-bottom: 8px;
}
.code-toolbar .hint {
  font-size: 12px;
  color: var(--color-text-3);
}
.code-toolbar .grow { flex: 1; }

/* 编辑 / 预览 切换：与 MCP 新增弹窗「录入方式」同款分段控件 */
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
  font-family: inherit;
  color: var(--color-text-3);
  cursor: pointer;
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

/* ===== 代码面板（主题化：暗色 = atom-one-dark 配色，浅色 = GitHub light 配色） ===== */
.code-area {
  --code-bg: #282c34;
  --code-text: #abb2bf;
  --code-caret: #f1f5f9;
  --code-placeholder: #6b7280;
  position: relative;
  height: 420px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: var(--code-bg);
  overflow: hidden;
}
html[data-theme="light"] .code-area {
  --code-bg: #f6f8fa;
  --code-text: #1f2328;
  --code-caret: #1f2328;
  --code-placeholder: #9ca3af;
  border-color: #d0d7de;
}

.code-area .code-pre {
  position: absolute;
  inset: 0;
  margin: 0;
  padding: 12px 14px;
  font-family: var(--font-mono);
  font-size: 13px;
  line-height: 1.6;
  color: var(--code-text);
  white-space: pre;
  overflow: auto;
  tab-size: 4;
  background: transparent;
}
.code-area .code-pre code {
  font-family: inherit;
  background: transparent;
}
.code-area .code-empty {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-3);
  font-size: 13px;
}

/* 编辑模式：所见即所得普通文本域（不做双层叠放，避免选中/输入重影） */
.code-area .code-textarea {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  padding: 12px 14px;
  margin: 0;
  border: 0;
  outline: none;
  resize: none;
  background: transparent;
  color: var(--code-text);
  -webkit-text-fill-color: var(--code-text);
  caret-color: var(--code-caret);
  font-family: var(--font-mono);
  font-size: 13px;
  line-height: 1.6;
  white-space: pre;
  overflow-wrap: normal;
  overflow: auto;
  tab-size: 4;
  box-sizing: border-box;
}
.code-area .code-textarea::placeholder {
  color: var(--code-placeholder);
  -webkit-text-fill-color: var(--code-placeholder);
}
html[data-theme="light"] .code-area .code-textarea::placeholder {
  color: var(--code-placeholder) !important;
  -webkit-text-fill-color: var(--code-placeholder) !important;
}

/* ===== highlight.js token 配色（v-html 生成，需 :deep 穿透；编辑层与预览层共用） ===== */
.code-area :deep(.hljs-keyword) { color: #c678dd; }
.code-area :deep(.hljs-string) { color: #98c379; }
.code-area :deep(.hljs-comment) { color: #5c6370; font-style: italic; }
.code-area :deep(.hljs-number), .code-area :deep(.hljs-literal) { color: #d19a66; }
.code-area :deep(.hljs-built_in) { color: #e6c07b; }
.code-area :deep(.hljs-title), .code-area :deep(.hljs-title.function_) { color: #61afef; }
.code-area :deep(.hljs-operator) { color: #56b6c2; }
.code-area :deep(.hljs-params) { color: #abb2bf; }
.code-area :deep(.hljs-attr), .code-area :deep(.hljs-property), .code-area :deep(.hljs-variable) { color: #e06c75; }
.code-area :deep(.hljs-punctuation), .code-area :deep(.hljs-meta), .code-area :deep(.hljs-symbol) { color: #abb2bf; }
.code-area :deep(.hljs-name) { color: #e06c75; }

html[data-theme="light"] .code-area :deep(.hljs-keyword) { color: #cf222e !important; }
html[data-theme="light"] .code-area :deep(.hljs-string) { color: #0a3069 !important; }
html[data-theme="light"] .code-area :deep(.hljs-comment) { color: #6e7781 !important; font-style: italic; }
html[data-theme="light"] .code-area :deep(.hljs-number),
html[data-theme="light"] .code-area :deep(.hljs-literal) { color: #0550ae !important; }
html[data-theme="light"] .code-area :deep(.hljs-built_in) { color: #953800 !important; }
html[data-theme="light"] .code-area :deep(.hljs-title),
html[data-theme="light"] .code-area :deep(.hljs-title.function_) { color: #8250df !important; }
html[data-theme="light"] .code-area :deep(.hljs-operator) { color: #0550ae !important; }
html[data-theme="light"] .code-area :deep(.hljs-params) { color: #953800 !important; }
html[data-theme="light"] .code-area :deep(.hljs-attr),
html[data-theme="light"] .code-area :deep(.hljs-property),
html[data-theme="light"] .code-area :deep(.hljs-variable) { color: #0550ae !important; }
html[data-theme="light"] .code-area :deep(.hljs-punctuation),
html[data-theme="light"] .code-area :deep(.hljs-meta),
html[data-theme="light"] .code-area :deep(.hljs-symbol) { color: #57606a !important; }
html[data-theme="light"] .code-area :deep(.hljs-name) { color: #116329 !important; }

.test-bar {
  display: flex; align-items: center; gap: 12px;
  margin-bottom: 12px;
}
.test-bar .grow { flex: 1; }

/* 结果卡 */
.result-card { margin-bottom: 12px; }
.result-card.is-ok { border-color: rgba(16, 185, 129, 0.35); }
.result-card.is-fail { border-color: rgba(244, 63, 94, 0.35); }
.result-meta {
  display: flex; align-items: center; gap: 6px;
  margin-bottom: 8px;
}
.result-meta .grow { flex: 1; }
.result-error, .result-json {
  background: var(--bg-elev-2);
  padding: 8px 10px;
  border-radius: 4px;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 12px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-all;
  margin: 4px 0 0;
  max-height: 240px;
  overflow: auto;
}
.result-error { color: #f43f5e; }
.result-json { color: #10b981; }

/* env vars 表格 */
.envvars-block {
  margin-top: 16px;
}
.envvars-table {
  width: 100%;
}
/* 测试 TAB：输入参数表（与环境变量表同风格） */
.test-params-table {
  width: 100%;
}
.test-params-table .kv-k {
  font-family: var(--font-mono);
  color: var(--color-primary);
  font-size: 12px;
}
html[data-theme="light"] .test-params-table .kv-k { color: #0076a6 !important; }
.envvars-table .kv-k {
  font-family: var(--font-mono);
  color: var(--color-primary);
  font-size: 12px;
}
.envvars-table .kv-v {
  font-family: var(--font-mono);
  color: var(--color-text-2);
  font-size: 12px;
  word-break: break-all;
}
html[data-theme="light"] .envvars-table .kv-k { color: #0076a6 !important; }

/* 渲染后的入参 */
.rendered-block {
  margin-top: 16px;
}
.rendered-table {
  width: 100%;
}
.rendered-table .kv-k {
  font-family: var(--font-mono);
  color: var(--color-primary);
  font-size: 12px;
}
.rendered-table .kv-v {
  font-family: var(--font-mono);
  color: var(--color-text-2);
  font-size: 12px;
  word-break: break-all;
}
.rendered-table .kv-rendered {
  color: #10b981;
}
html[data-theme="light"] .rendered-table .kv-rendered { color: #047857 !important; }

/* ===== 调试控制台（主题化：暗色控制台 / 浅色控制台） ===== */
.debug-console {
  --console-bg: #1e1e1e;
  --console-bar: #2d2d2d;
  --console-title: #cbd5e1;
  --console-text: #cbd5e1;
  --console-stderr: #fbbf24;
  --console-accent: #00d4ff;
  margin-top: 8px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: var(--console-bg);
  overflow: hidden;
}
html[data-theme="light"] .debug-console {
  --console-bg: #f6f8fa;
  --console-bar: #eaeef2;
  --console-title: #57606a;
  --console-text: #1f2328;
  --console-stderr: #9a6700;
  --console-accent: #0076a6;
  border-color: #d0d7de;
}
.debug-title {
  display: flex; align-items: center; gap: 6px;
  padding: 8px 12px;
  background: var(--console-bar);
  color: var(--console-title);
  font-size: 12px;
  font-weight: 600;
}
html[data-theme="light"] .debug-console .debug-title {
  color: var(--console-title) !important;
}
.debug-tabs { background: var(--console-bg); }
.debug-tabs :deep(.el-tabs__header) {
  margin: 0;
  padding: 0 8px;
  background: var(--console-bar);
  border-bottom: 1px solid var(--color-border);
}
.debug-tabs :deep(.el-tabs__item) {
  color: var(--console-title);
  height: 34px; line-height: 34px;
  font-size: 12px;
  font-family: var(--font-mono);
}
.debug-tabs :deep(.el-tabs__item.is-active),
.debug-tabs :deep(.el-tabs__item:hover) { color: var(--console-accent); }
.debug-tabs :deep(.el-tabs__active-bar) { background-color: var(--console-accent); }
.debug-tabs :deep(.el-tabs__content) { padding: 0; }
.console-pane {
  margin: 0;
  padding: 10px 14px;
  min-height: 72px;
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 260px;
  overflow: auto;
  color: var(--console-text);
}
html[data-theme="light"] .debug-console .console-pane {
  color: var(--console-text) !important;
}
.console-stderr { color: var(--console-stderr); }
html[data-theme="light"] .debug-console .console-stderr {
  color: var(--console-stderr) !important;
}
.console-stdout { color: var(--console-text); }
html[data-theme="light"] .debug-console .muted-block {
  color: var(--console-title) !important;
}

.footer-bar {
  display: flex; align-items: center; gap: 12px;
  width: 100%;
}
.footer-bar .footer-hint {
  flex: 1;
  font-size: 12px;
  color: var(--color-text-3);
  display: inline-flex; align-items: center; gap: 4px;
}
</style>
