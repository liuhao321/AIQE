<template>
  <div class="node-panel">
    <div v-if="!node" class="panel-empty">
      <el-empty description="在左侧选择一个节点进行编辑" />
    </div>

    <template v-else>
      <!-- 顶部只读摘要 -->
      <div class="node-summary">
        <el-tag size="small" :type="isFunction ? 'primary' : 'success'" effect="plain">
          {{ isFunction ? '函数' : '用例' }}
        </el-tag>
        <span class="summary-title">{{ node.title || '(未命名)' }}</span>
        <span class="summary-id">ID: <code class="mono">{{ node.source_id }}</code></span>
      </div>

      <div class="panel-tip">
        <el-icon><InfoFilled /></el-icon>
        <span>配置修改即时生效；点击页面顶部「保存」后才会写入编排 yaml 文件。</span>
      </div>

      <el-tabs v-model="activeTab" class="node-panel-tabs">
        <!-- TAB1 配置：input_datas + output_datas 直接编辑 -->
        <el-tab-pane label="配置" name="config">
          <div class="cfg-section">
            <div class="cfg-head">
              <span class="cfg-title">输入参数 ({{ inputList.length }})</span>
              <span class="grow" />
              <el-button
                v-if="isCase"
                size="small"
                :icon="MagicStick"
                :loading="yamlLoading"
                @click="onDetectVars"
              >识别变量</el-button>
              <el-button size="small" :icon="Plus" @click="addInput">添加输入</el-button>
            </div>
            <div v-if="!inputList.length" class="cfg-empty">（暂无输入参数）</div>
            <div v-else class="cfg-list">
              <div v-for="(it, idx) in inputList" :key="`in-${idx}`" class="cfg-row">
                <el-input v-model="it.name" placeholder="参数名（如 手机号）" class="cfg-name" size="small" />
                <el-input v-model="it.value" placeholder="值（字面量或 {{变量名}}）" class="cfg-value" size="small" />
                <el-button size="small" link type="danger" :icon="Delete" @click="removeInput(idx)" />
              </div>
            </div>
          </div>

          <div class="cfg-section">
            <div class="cfg-head">
              <span class="cfg-title">输出参数 ({{ outputList.length }})</span>
              <el-button size="small" :icon="Plus" @click="addOutput">添加输出</el-button>
            </div>
            <div v-if="!outputList.length" class="cfg-empty">（暂无输出参数）</div>
            <div v-else class="cfg-list">
              <div v-for="(it, idx) in outputList" :key="`out-${idx}`" class="cfg-row">
                <el-input v-model="it.name" placeholder="参数名（如 手机号）" class="cfg-name" size="small" />
                <el-input v-model="it.value" placeholder="值（如 phone_number）" class="cfg-value" size="small" />
                <el-button size="small" link type="danger" :icon="Delete" @click="removeOutput(idx)" />
              </div>
            </div>
          </div>

          <div class="cfg-hint">
            <el-icon><InfoFilled /></el-icon>
            <span>值可以是字面量（<code>13800138000</code>）或引用上游输出（<code v-pre>{{手机号}}</code>）。</span>
          </div>
        </el-tab-pane>

        <!-- TAB2 Yaml：仅测试用例节点显示此 tab -->
        <el-tab-pane v-if="isCase" label="Yaml" name="yaml">
          <div v-loading="yamlLoading" class="raw-pane">
            <div v-if="caseYaml" class="code-view">
              <div class="code-gutter">
                <div v-for="n in lineCount(caseYaml)" :key="n" class="gutter-no">{{ n }}</div>
              </div>
              <pre class="code-body"><code class="hljs" v-html="highlightedHtml"></code></pre>
            </div>
            <el-empty v-else-if="!yamlLoading" description="该用例 yaml 暂不可读" />
          </div>
        </el-tab-pane>

        <!-- TAB3 py 脚本：仅函数节点显示此 tab -->
        <el-tab-pane v-if="isFunction" label="py 脚本" name="py">
          <div v-loading="pyLoading" class="raw-pane">
            <div v-if="pyBody" class="code-view">
              <div class="code-gutter">
                <div v-for="n in lineCount(pyBody)" :key="n" class="gutter-no">{{ n }}</div>
              </div>
              <pre class="code-body"><code class="hljs" v-html="highlightedHtml"></code></pre>
            </div>
            <el-empty v-else-if="!pyLoading" description="该函数 .py 暂不可读" />
          </div>
        </el-tab-pane>
      </el-tabs>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus, Delete, InfoFilled, MagicStick } from '@element-plus/icons-vue'
import hljs from 'highlight.js/lib/core'
import yamlLang from 'highlight.js/lib/languages/yaml'
import pythonLang from 'highlight.js/lib/languages/python'
import { testcaseApi } from '../../../api/testcase.js'
import { functionApi } from '../../../api/function.js'

hljs.registerLanguage('yaml', yamlLang)
hljs.registerLanguage('python', pythonLang)

const props = defineProps({
  node: { type: Object, default: null },
  projectId: { type: String, default: '' },
})

// 节点类型判断
const isFunction = computed(() => props.node?.type === 'dynamic-function')
const isCase = computed(() => !!props.node && !isFunction.value)

const activeTab = ref('config')

// 直接编辑 node 上的参数列表（未点页面顶部「保存」前不会落盘）
const inputList = computed(() => props.node?.input_datas || [])
const outputList = computed(() => props.node?.output_datas || [])

function ensureList(node, key) {
  if (!Array.isArray(node[key])) node[key] = []
  return node[key]
}
function addInput() { ensureList(props.node, 'input_datas').push({ name: '', value: '' }) }
function removeInput(i) { props.node.input_datas.splice(i, 1) }
function addOutput() { ensureList(props.node, 'output_datas').push({ name: '', value: '' }) }
function removeOutput(i) { props.node.output_datas.splice(i, 1) }

// 识别用例 Yaml 中的 {{变量}} 引用，追加为输入参数（同名去重）
async function onDetectVars() {
  if (!caseYaml.value) {
    await loadCaseYaml()
  }
  if (!caseYaml.value) {
    ElMessage.warning('用例 yaml 为空或未加载，无法识别变量')
    return
  }
  const found = new Set()
  const re = /\{\{\s*([^{}\s][^}]*?)\s*\}\}/g
  let m
  while ((m = re.exec(caseYaml.value)) !== null) {
    found.add(m[1].trim())
  }
  if (!found.size) {
    ElMessage.info('Yaml 中未识别到 {{变量}} 引用')
    return
  }
  const existing = new Set(
    inputList.value.map((it) => (it.name || '').trim()).filter(Boolean),
  )
  const added = [...found].filter((n) => !existing.has(n))
  added.forEach((n) => ensureList(props.node, 'input_datas').push({ name: n, value: '' }))
  if (added.length) {
    ElMessage.success(`识别到 ${found.size} 个变量，新增 ${added.length} 个（同名已去重）`)
  } else {
    ElMessage.info(`识别到 ${found.size} 个变量，均已存在于输入参数中`)
  }
}

// TAB2 Yaml 加载（仅 case 节点）
const caseYaml = ref('')
const yamlLoading = ref(false)
async function loadCaseYaml() {
  if (!isCase.value || !props.node) return
  if (!props.projectId) {
    ElMessage.warning('缺少 projectId，无法读取用例 yaml')
    return
  }
  yamlLoading.value = true
  try {
    const r = await testcaseApi.detail(
      props.projectId,
      props.node.source_id,
      props.node.case_type || props.node.type,
    )
    if (!r.ok) {
      ElMessage.error(r.message || '读取用例 yaml 失败')
      caseYaml.value = ''
      return
    }
    caseYaml.value = r.data?.raw_yaml || ''
  } catch (e) {
    ElMessage.error(e.message || '读取用例 yaml 失败')
    caseYaml.value = ''
  } finally {
    yamlLoading.value = false
  }
}

// TAB3 py 加载（仅 function 节点）
const pyBody = ref('')
const pyLoading = ref(false)
async function loadPyBody() {
  if (!isFunction.value || !props.node) return
  if (!props.projectId) {
    ElMessage.warning('缺少 projectId，无法读取函数 py')
    return
  }
  pyLoading.value = true
  try {
    // 先 list 一次，按 code 找到函数 meta 后取 codeBody
    const listR = await functionApi.list(props.projectId, { includeDisabled: true })
    if (!listR.ok) {
      ElMessage.error(listR.message || '读取函数列表失败')
      return
    }
    const fn = (listR.data || []).find((f) => f.code === props.node.source_id)
    if (!fn) {
      ElMessage.error(`未找到函数：${props.node.source_id}`)
      return
    }
    pyBody.value = fn.codeBody || ''
  } catch (e) {
    ElMessage.error(e.message || '读取函数 .py 失败')
  } finally {
    pyLoading.value = false
  }
}

// tab 切换时按需加载
watch(activeTab, (tab) => {
  if (tab === 'yaml' && isCase.value && !caseYaml.value) loadCaseYaml()
  if (tab === 'py' && isFunction.value && !pyBody.value) loadPyBody()
})

// 切换选中节点：重置 tab 与缓存
watch(
  () => props.node,
  () => {
    activeTab.value = 'config'
    caseYaml.value = ''
    pyBody.value = ''
  },
)

function lineCount(text) {
  return String(text || '').split(/\r?\n/).length
}

// 按当前 tab 对 yaml / py 做语法高亮（输出 HTML 片段，v-html 渲染）
const highlightedHtml = computed(() => {
  if (activeTab.value === 'yaml' && caseYaml.value) {
    return hljs.highlight(caseYaml.value, { language: 'yaml' }).value
  }
  if (activeTab.value === 'py' && pyBody.value) {
    return hljs.highlight(pyBody.value, { language: 'python' }).value
  }
  return ''
})
</script>

<style scoped>
.node-panel {
  flex: 1; min-height: 0;
  height: 100%;
  display: flex;
  flex-direction: column;
}
.panel-empty {
  height: 100%;
  display: flex; align-items: center; justify-content: center;
}

.node-summary {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 14px;
  background: rgba(0, 212, 255, 0.04);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  margin-bottom: 10px;
  flex-shrink: 0;
}
.node-summary .summary-title {
  font-weight: 600;
  font-size: 14px;
  color: var(--color-text);
  word-break: break-all;
}
.node-summary .summary-id {
  font-size: 12px;
  color: var(--color-text-3);
  font-family: var(--font-mono);
  margin-left: auto;
  flex-shrink: 0;
}
.node-summary .mono { color: var(--color-text-2); }

.panel-tip {
  display: flex; align-items: center; gap: 6px;
  font-size: 12px;
  color: var(--color-text-3);
  margin-bottom: 10px;
  flex-shrink: 0;
}

.node-panel-tabs { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.node-panel-tabs :deep(.el-tabs__content) { flex: 1; min-height: 0; overflow: auto; }
.node-panel-tabs :deep(.el-tab-pane) { height: 100%; }

.cfg-section { margin-bottom: 18px; }
.cfg-head {
  display: flex; align-items: center; gap: 8px;
  margin-bottom: 8px;
}
.cfg-head .grow { flex: 1; }
.cfg-title {
  font-weight: 600;
  font-size: 13px;
  color: var(--color-text);
}
.cfg-empty {
  padding: 16px;
  text-align: center;
  color: var(--color-text-3);
  font-style: italic;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-sm);
}
.cfg-list { display: flex; flex-direction: column; gap: 6px; }
.cfg-row {
  display: flex; align-items: center; gap: 8px;
}
.cfg-name { width: 200px; flex-shrink: 0; }
.cfg-value { flex: 1; min-width: 0; }

.cfg-hint {
  display: flex; align-items: center; gap: 6px;
  font-size: 12px;
  color: var(--color-text-3);
  margin-top: 8px;
  padding: 6px 10px;
  background: rgba(0, 212, 255, 0.05);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-sm);
}
.cfg-hint code { font-family: var(--font-mono); }

/* ======== 代码块（Yaml / py 脚本）：主题感知高亮 + 行号 ======== */
.raw-pane {
  height: 100%;
  min-height: 180px;
  display: flex; align-items: stretch;
}
.raw-pane > * { flex: 1; min-width: 0; }

/* 深色主题（默认）：GitHub Dark 配色 */
.code-view {
  --code-bg: #0b1120;
  --code-text: #cbd5e1;
  --code-lineno: #4d5b74;
  --code-gutter-border: rgba(148, 163, 184, 0.16);
  --hl-comment: #8b949e;
  --hl-attr: #7ee787;
  --hl-string: #a5d6ff;
  --hl-number: #79c0ff;
  --hl-literal: #79c0ff;
  --hl-keyword: #ff7b72;
  --hl-title: #d2a8ff;
  --hl-builtin: #ffa657;
  --hl-meta: #8b949e;

  display: flex; align-items: stretch;
  background: var(--code-bg);
  color: var(--code-text);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  overflow: auto;
  font-family: var(--font-mono);
  font-size: 12.5px;
  line-height: 1.65;
}
/* 浅色主题：GitHub Light 配色 */
html[data-theme="light"] .code-view {
  --code-bg: #f8fafc;
  --code-text: #334155;
  --code-lineno: #94a3b8;
  --code-gutter-border: rgba(51, 65, 85, 0.12);
  --hl-comment: #6e7781;
  --hl-attr: #116329;
  --hl-string: #0a3069;
  --hl-number: #0550ae;
  --hl-literal: #0550ae;
  --hl-keyword: #cf222e;
  --hl-title: #8250df;
  --hl-builtin: #953800;
  --hl-meta: #6e7781;
}

/* 行号列：横向滚动时固定在左侧 */
.code-gutter {
  position: sticky; left: 0; z-index: 1;
  flex-shrink: 0;
  padding: 10px 0;
  background: var(--code-bg);
  border-right: 1px solid var(--code-gutter-border);
  text-align: right;
  user-select: none;
}
.gutter-no {
  padding-right: 12px;
  color: var(--code-lineno);
  font-size: 11.5px;
}
.code-body {
  margin: 0;
  padding: 10px 16px;
  flex: 1;
}
.code-body code {
  font-family: inherit;
  color: var(--code-text);
  /* 注意：这里不能设 -webkit-text-fill-color（可继承，会压过高亮 span 的 color，
     导致深色主题 token 全变白）；浅色主题的全局强制规则单独在下方覆盖 */
  background: transparent;
  padding: 0;
  white-space: pre;
}
/* 浅色主题下 index.css 有全局强制黑字规则 (0,3,1)，这里用更高特异性 + 双属性覆盖 */
html[data-theme="light"] .code-view .gutter-no {
  color: #94a3b8 !important;
  -webkit-text-fill-color: #94a3b8 !important;
}
html[data-theme="light"] .code-view .code-body code {
  color: #334155 !important;
  -webkit-text-fill-color: #334155 !important;
}
/* highlight.js 令牌配色（v-html 内容需用 :deep 穿透 scoped）*/
.code-body :deep(.hljs-comment),
.code-body :deep(.hljs-meta) { color: var(--hl-comment); font-style: italic; }
.code-body :deep(.hljs-attr),
.code-body :deep(.hljs-attribute),
.code-body :deep(.hljs-name) { color: var(--hl-attr); }
.code-body :deep(.hljs-string),
.code-body :deep(.hljs-bullet) { color: var(--hl-string); }
.code-body :deep(.hljs-number),
.code-body :deep(.hljs-literal) { color: var(--hl-number); }
.code-body :deep(.hljs-keyword),
.code-body :deep(.hljs-tag) { color: var(--hl-keyword); }
.code-body :deep(.hljs-title),
.code-body :deep(.hljs-title.function_),
.code-body :deep(.hljs-title.class_) { color: var(--hl-title); }
.code-body :deep(.hljs-built_in),
.code-body :deep(.hljs-type),
.code-body :deep(.hljs-symbol),
.code-body :deep(.hljs-variable),
.code-body :deep(.hljs-params) { color: var(--hl-builtin); }
</style>
