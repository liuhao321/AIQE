<template>
  <div class="apidoc-view" :class="{ 'is-light': isLight, 'is-edit': editMode }">
    <!-- 顶部工具栏 -->
    <div class="ad-toolbar">
      <span class="toolbar-info">
        <el-icon><Document /></el-icon>
        <span>接口文档</span>
        <el-tag size="small" effect="plain" type="warning">convert: apidoc</el-tag>
      </span>
      <div class="toolbar-actions">
        <el-button-group>
          <el-button size="small" :type="editMode ? 'primary' : ''" @click="editMode = !editMode">
            {{ editMode ? '预览模式' : '编辑模式' }}
          </el-button>
        </el-button-group>
        <el-button
          type="warning"
          size="small"
          :icon="Position"
          @click="debugOpen = true"
          title="打开 Postman 风格在线调试面板"
        >在线调试</el-button>
        <el-button type="primary" size="small" :icon="Check" :loading="saving" @click="onSave">
          保存到磁盘
        </el-button>
      </div>
    </div>

    <div class="ad-body">
      <!-- 左：表单（占满整宽，调试改到弹窗） -->
      <main class="ad-main">
        <div v-loading="loading" class="left-scroll">
          <!-- 基本信息：表格形式（与 URL 参数等表格风格统一） -->
          <section class="card" v-if="parsed.basic && Object.keys(parsed.basic).length || editMode">
            <h3 class="card-title">基本信息</h3>
            <el-table :data="basicRows" border size="small">
              <el-table-column prop="k" label="字段名" width="140" />
              <el-table-column label="值">
                <template #default="{ row }">
                  <el-input
                    v-if="editMode"
                    :model-value="row.v"
                    size="small"
                    placeholder="待补充"
                    @update:model-value="v => setBasicCell(row, v)"
                  />
                  <div v-else class="basic-value" :title="row.v || '待补充'">{{ row.v || '待补充' }}</div>
                </template>
              </el-table-column>
            </el-table>
          </section>

          <!-- URL 参数 -->
          <section class="card" v-if="parsed.urlParams || editMode">
            <h3 class="card-title">URL 参数</h3>
            <el-table :data="parsed.urlParams?.rows || []" border size="small">
              <el-table-column label="参数名" width="140">
                <template #default="{ row }">
                  <el-input v-if="editMode" v-model="row[0]" size="small" />
                  <code v-else class="mono">{{ row[0] }}</code>
                </template>
              </el-table-column>
              <el-table-column label="值">
                <template #default="{ row }">
                  <el-input v-if="editMode" v-model="row[1]" size="small" />
                  <code v-else class="mono">{{ row[1] }}</code>
                </template>
              </el-table-column>
              <el-table-column label="说明">
                <template #default="{ row }">
                  <el-input v-if="editMode" v-model="row[2]" size="small" />
                  <span v-else>{{ row[2] }}</span>
                </template>
              </el-table-column>
              <el-table-column v-if="editMode" label="" width="60">
                <template #default="{ $index }">
                  <el-button link type="danger" :icon="Delete" @click="removeRow('urlParams', $index)" />
                </template>
              </el-table-column>
            </el-table>
            <el-button v-if="editMode" link type="primary" :icon="Plus" @click="addRow('urlParams')">添加行</el-button>
          </section>

          <!-- 请求头参数 -->
          <section class="card" v-if="parsed.headers || editMode">
            <h3 class="card-title">请求头参数</h3>
            <el-table :data="parsed.headers?.rows || []" border size="small">
              <el-table-column label="字段名" width="160">
                <template #default="{ row }">
                  <el-input v-if="editMode" v-model="row[0]" size="small" />
                  <code v-else class="mono">{{ row[0] }}</code>
                </template>
              </el-table-column>
              <el-table-column label="值">
                <template #default="{ row }">
                  <el-input v-if="editMode" v-model="row[1]" size="small" />
                  <code v-else class="mono">{{ row[1] }}</code>
                </template>
              </el-table-column>
              <el-table-column label="说明">
                <template #default="{ row }">
                  <el-input v-if="editMode" v-model="row[2]" size="small" />
                  <span v-else>{{ row[2] }}</span>
                </template>
              </el-table-column>
              <el-table-column v-if="editMode" label="" width="60">
                <template #default="{ $index }">
                  <el-button link type="danger" :icon="Delete" @click="removeRow('headers', $index)" />
                </template>
              </el-table-column>
            </el-table>
            <el-button v-if="editMode" link type="primary" :icon="Plus" @click="addRow('headers')">添加行</el-button>
          </section>

          <!-- 请求体格式 + 请求体参数定义 -->
          <section class="card" v-if="parsed.reqType || parsed.reqBody || editMode">
            <h3 class="card-title">请求体</h3>
            <div v-if="parsed.reqType" class="sub-info">
              <span class="sub-label">格式：</span>
              <el-tag v-for="(r, i) in (parsed.reqType.rows || [])" :key="i" size="small" effect="plain" class="mr-6">
                {{ r[0] }} · {{ r[1] }}
              </el-tag>
            </div>
            <el-table v-if="parsed.reqBody || editMode" :data="parsed.reqBody?.rows || []" border size="small">
              <el-table-column label="参数名" width="140">
                <template #default="{ row }">
                  <el-input v-if="editMode" v-model="row[0]" size="small" />
                  <code v-else class="mono">{{ row[0] }}</code>
                </template>
              </el-table-column>
              <el-table-column label="必填" width="80">
                <template #default="{ row }">
                  <el-select v-if="editMode" v-model="row[1]" size="small">
                    <el-option label="是" value="是" />
                    <el-option label="否" value="否" />
                  </el-select>
                  <span v-else>{{ row[1] }}</span>
                </template>
              </el-table-column>
              <el-table-column label="类型" width="100">
                <template #default="{ row }">
                  <el-input v-if="editMode" v-model="row[2]" size="small" />
                  <code v-else class="mono">{{ row[2] }}</code>
                </template>
              </el-table-column>
              <el-table-column label="说明">
                <template #default="{ row }">
                  <el-input v-if="editMode" v-model="row[3]" size="small" />
                  <span v-else>{{ row[3] }}</span>
                </template>
              </el-table-column>
              <el-table-column label="生成规则">
                <template #default="{ row }">
                  <el-input v-if="editMode" v-model="row[4]" size="small" />
                  <span v-else>{{ row[4] }}</span>
                </template>
              </el-table-column>
              <el-table-column v-if="editMode" label="" width="60">
                <template #default="{ $index }">
                  <el-button link type="danger" :icon="Delete" @click="removeRow('reqBody', $index)" />
                </template>
              </el-table-column>
            </el-table>
            <el-button v-if="editMode" link type="primary" :icon="Plus" @click="addRow('reqBody', 5)">添加行</el-button>
          </section>

          <!-- 请求示例 -->
          <section class="card" v-if="parsed.reqExample || editMode">
            <h3 class="card-title">请求示例</h3>
            <template v-if="editMode">
              <el-input
                v-model="reqExampleText"
                type="textarea"
                :rows="6"
                spellcheck="false"
                class="mono"
                placeholder="JSON 请求体"
              />
            </template>
            <template v-else>
              <div class="code-head">
                <el-tag size="small" effect="plain">{{ (parsed.reqExample?.lang || 'json').toUpperCase() }}</el-tag>
                <el-button link :icon="CopyDocument" @click="copyExample(reqExampleText)">复制</el-button>
              </div>
              <pre class="code-pre mono"><code class="hljs" v-html="reqExampleHighlighted"></code></pre>
            </template>
          </section>

          <!-- 5.1 正常响应 -->
          <section class="card" v-if="parsed.respHeader || parsed.respType || parsed.respBody || parsed.respExample || editMode">
            <h3 class="card-title">5.1 正常响应</h3>

            <!-- 5.1.1 正常响应头 -->
            <div class="sec-block">
              <h4 class="sec-title">5.1.1 正常响应头</h4>
              <el-table :data="parsed.respHeader?.rows || []" border size="small">
                <el-table-column label="字段名" width="160">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[0]" size="small" />
                    <code v-else class="mono">{{ row[0] }}</code>
                  </template>
                </el-table-column>
                <el-table-column label="值">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[1]" size="small" />
                    <code v-else class="mono">{{ row[1] }}</code>
                  </template>
                </el-table-column>
                <el-table-column label="说明">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[2]" size="small" />
                    <span v-else>{{ row[2] }}</span>
                  </template>
                </el-table-column>
                <el-table-column v-if="editMode" label="" width="60">
                  <template #default="{ $index }">
                    <el-button link type="danger" :icon="Delete" @click="removeRow('respHeader', $index)" />
                  </template>
                </el-table-column>
              </el-table>
              <el-button v-if="editMode" link type="primary" :icon="Plus" @click="addRow('respHeader')">添加行</el-button>
            </div>

            <!-- 5.1.2 正常响应体格式 -->
            <div class="sec-block">
              <h4 class="sec-title">5.1.2 正常响应体格式</h4>
              <el-table :data="parsed.respType?.rows || []" border size="small">
                <el-table-column label="类型" width="140">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[0]" size="small" />
                    <code v-else class="mono">{{ row[0] }}</code>
                  </template>
                </el-table-column>
                <el-table-column label="说明">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[1]" size="small" />
                    <span v-else>{{ row[1] }}</span>
                  </template>
                </el-table-column>
                <el-table-column v-if="editMode" label="" width="60">
                  <template #default="{ $index }">
                    <el-button link type="danger" :icon="Delete" @click="removeRow('respType', $index)" />
                  </template>
                </el-table-column>
              </el-table>
              <el-button v-if="editMode" link type="primary" :icon="Plus" @click="addRow('respType', 2)">添加行</el-button>
            </div>

            <!-- 5.1.3 正常响应体参数 -->
            <div class="sec-block">
              <h4 class="sec-title">5.1.3 正常响应体参数</h4>
              <el-table :data="parsed.respBody?.rows || []" border size="small">
                <el-table-column label="参数路径" width="160">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[0]" size="small" />
                    <code v-else class="mono">{{ row[0] }}</code>
                  </template>
                </el-table-column>
                <el-table-column label="类型" width="100">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[1]" size="small" />
                    <code v-else class="mono">{{ row[1] }}</code>
                  </template>
                </el-table-column>
                <el-table-column label="说明">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[2]" size="small" />
                    <span v-else>{{ row[2] }}</span>
                  </template>
                </el-table-column>
                <el-table-column v-if="editMode" label="" width="60">
                  <template #default="{ $index }">
                    <el-button link type="danger" :icon="Delete" @click="removeRow('respBody', $index)" />
                  </template>
                </el-table-column>
              </el-table>
              <el-button v-if="editMode" link type="primary" :icon="Plus" @click="addRow('respBody')">添加行</el-button>
            </div>

            <!-- 5.1.4 正常响应示例 -->
            <div class="sec-block">
              <h4 class="sec-title">5.1.4 正常响应示例</h4>
              <template v-if="editMode">
                <el-input
                  v-model="respExampleText"
                  type="textarea"
                  :rows="6"
                  spellcheck="false"
                  class="mono"
                  placeholder="JSON 响应体"
                />
              </template>
              <template v-else>
                <div class="code-head">
                  <el-tag size="small" effect="plain">{{ (parsed.respExample?.lang || 'json').toUpperCase() }}</el-tag>
                  <el-button link :icon="CopyDocument" @click="copyExample(respExampleText)">复制</el-button>
                </div>
                <pre class="code-pre mono"><code class="hljs" v-html="respExampleHighlighted"></code></pre>
              </template>
            </div>
          </section>

          <!-- 5.2 异常响应 -->
          <section class="card" v-if="parsed.errStatus || parsed.errBody || parsed.errExample || editMode">
            <h3 class="card-title">5.2 异常响应</h3>

            <!-- 5.2.1 异常响应状态码 -->
            <div class="sec-block">
              <h4 class="sec-title">5.2.1 异常响应状态码</h4>
              <el-table :data="parsed.errStatus?.rows || []" border size="small">
                <el-table-column label="场景" width="240">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[0]" size="small" />
                    <span v-else>{{ row[0] }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="code" width="100">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[1]" size="small" />
                    <code v-else class="mono">{{ row[1] }}</code>
                  </template>
                </el-table-column>
                <el-table-column label="msg">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[2]" size="small" />
                    <span v-else>{{ row[2] }}</span>
                  </template>
                </el-table-column>
                <el-table-column v-if="editMode" label="" width="60">
                  <template #default="{ $index }">
                    <el-button link type="danger" :icon="Delete" @click="removeRow('errStatus', $index)" />
                  </template>
                </el-table-column>
              </el-table>
              <el-button v-if="editMode" link type="primary" :icon="Plus" @click="addRow('errStatus', 3)">添加行</el-button>
            </div>

            <!-- 5.2.2 异常响应体参数 -->
            <div class="sec-block">
              <h4 class="sec-title">5.2.2 异常响应体参数</h4>
              <el-table :data="parsed.errBody?.rows || []" border size="small">
                <el-table-column label="参数路径" width="160">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[0]" size="small" />
                    <code v-else class="mono">{{ row[0] }}</code>
                  </template>
                </el-table-column>
                <el-table-column label="类型" width="100">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[1]" size="small" />
                    <code v-else class="mono">{{ row[1] }}</code>
                  </template>
                </el-table-column>
                <el-table-column label="说明">
                  <template #default="{ row }">
                    <el-input v-if="editMode" v-model="row[2]" size="small" />
                    <span v-else>{{ row[2] }}</span>
                  </template>
                </el-table-column>
                <el-table-column v-if="editMode" label="" width="60">
                  <template #default="{ $index }">
                    <el-button link type="danger" :icon="Delete" @click="removeRow('errBody', $index)" />
                  </template>
                </el-table-column>
              </el-table>
              <el-button v-if="editMode" link type="primary" :icon="Plus" @click="addRow('errBody')">添加行</el-button>
            </div>

            <!-- 5.2.3 异常响应示例 -->
            <div class="sec-block">
              <h4 class="sec-title">5.2.3 异常响应示例</h4>
              <template v-if="editMode">
                <el-input
                  v-model="errExampleText"
                  type="textarea"
                  :rows="6"
                  spellcheck="false"
                  class="mono"
                  placeholder="JSON 异常响应体"
                />
              </template>
              <template v-else>
                <div class="code-head">
                  <el-tag size="small" effect="plain">{{ (parsed.errExample?.lang || 'json').toUpperCase() }}</el-tag>
                  <el-button link :icon="CopyDocument" @click="copyExample(errExampleText)">复制</el-button>
                </div>
                <pre class="code-pre mono"><code class="hljs" v-html="errExampleHighlighted"></code></pre>
              </template>
            </div>
          </section>

          <el-empty v-if="!hasContent" description="此 .md 没有按 apidoc 规范组织章节" />
        </div>
      </main>
    </div>

    <!-- 在线调试弹窗（Postman 风格） -->
    <RequestDebugDialog v-model="debugOpen" :doc="parsed" @sync-doc="onSyncFromDebug" />
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, watch, defineExpose, defineProps, defineEmits } from 'vue'
import { ElMessage } from 'element-plus'
import { Document, Check, Delete, Plus, Position, CopyDocument } from '@element-plus/icons-vue'
import hljs from 'highlight.js/lib/core'
import jsonLang from 'highlight.js/lib/languages/json'
import xmlLang from 'highlight.js/lib/languages/xml'
import { useThemeStore } from '../../stores/theme.js'
import { parseApidoc, serializeApidoc } from '../../utils/mdSections.js'
import RequestDebugDialog from './RequestDebugDialog.vue'

hljs.registerLanguage('json', jsonLang)
hljs.registerLanguage('xml', xmlLang) // xml 同时覆盖 html

/** 示例代码高亮（json/html/xml 自动嗅探，其余纯文本转义） */
function escapeHtml(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}
function highlightCode(text, lang) {
  const t = String(text || '')
  const probe = t.trim()
  let langName = lang || ''
  if (!['json', 'xml', 'html'].includes(langName)) {
    if (probe.startsWith('{') || probe.startsWith('[')) langName = 'json'
    else if (/<!doctype\s+html|<html[\s>]/i.test(probe)) langName = 'xml'
    else if (probe.startsWith('<?xml') || /^<\w+[\s\S]*>[\s\S]*<\/\w+>\s*$/.test(probe)) langName = 'xml'
    else langName = ''
  }
  const normalized = langName === 'json'
    ? (() => { try { return JSON.stringify(JSON.parse(t), null, 2) } catch { return t } })()
    : t
  if (!langName) return escapeHtml(normalized)
  try { return hljs.highlight(normalized, { language: langName === 'html' ? 'xml' : langName }).value }
  catch { return escapeHtml(normalized) }
}
const reqExampleHighlighted = computed(() => highlightCode(reqExampleText.value, parsed.reqExample?.lang))
const respExampleHighlighted = computed(() => highlightCode(respExampleText.value, parsed.respExample?.lang))
const errExampleHighlighted = computed(() => highlightCode(errExampleText.value, parsed.errExample?.lang))

async function copyExample(text) {
  try { await navigator.clipboard.writeText(String(text || '')); ElMessage.success('已复制') }
  catch { ElMessage.error('复制失败') }
}

const props = defineProps({
  path: { type: String, required: true },
  content: { type: String, default: '' },
})
const emit = defineEmits(['save'])

const theme = useThemeStore()
const isLight = computed(() => theme.mode === 'light')

// 基本信息固定字段（按真实数据的顺序）
const BASIC_FIELDS = ['接口ID', '接口名称', '请求方法', '请求路径', '完整URL示例', '描述']

// 基本信息表格行（字段名 | 值）
const basicRows = computed(() => BASIC_FIELDS.map(f => ({ k: f, v: parsed.basic?.[f] || '' })))

/** 编辑基本信息值单元格 */
function setBasicCell(row, val) {
  if (!parsed.basic) parsed.basic = {}
  parsed.basic[row.k] = val
}

/** 在线调试弹窗「同步到文档」：把调试配置写回 parsed（保存走原有 onSave） */
function onSyncFromDebug(payload = {}) {
  const { basic, urlParamsRows, headerRows, reqExampleText } = payload
  if (basic) {
    if (!parsed.basic) parsed.basic = {}
    Object.assign(parsed.basic, basic)
  }
  if (urlParamsRows?.length) {
    parsed.urlParams = { header: ['参数名', '值', '说明'], rows: urlParamsRows }
  }
  if (headerRows?.length) {
    parsed.headers = { header: ['字段名', '值', '说明'], rows: headerRows }
  }
  if (reqExampleText != null && reqExampleText !== '') {
    parsed.reqExample = { lang: payload.bodyType === 'form' ? 'text' : 'json', text: reqExampleText }
  }
}

const loading = ref(false)
const editMode = ref(false)
const saving = ref(false)
const debugOpen = ref(false)
const parsed = reactive({
  basic: null, urlParams: null, headers: null, reqType: null, reqBody: null,
  reqExample: null, respHeader: null, respType: null, respBody: null,
  respExample: null, errType: null, errBody: null, errExample: null, errStatus: null,
  raw: { sections: [] },
})
const originalSerialized = ref('')

const hasContent = computed(() => {
  return Object.entries(parsed).some(([k, v]) => k !== 'raw' && v)
})

// 各 JSON 示例的双向绑定代理
const reqExampleText = computed({
  get: () => parsed.reqExample?.text || '',
  set: (v) => {
    if (!parsed.reqExample) parsed.reqExample = { lang: 'json', text: '' }
    parsed.reqExample.text = v
  },
})
const respExampleText = computed({
  get: () => parsed.respExample?.text || '',
  set: (v) => {
    if (!parsed.respExample) parsed.respExample = { lang: 'json', text: '' }
    parsed.respExample.text = v
  },
})
const errExampleText = computed({
  get: () => parsed.errExample?.text || '',
  set: (v) => {
    if (!parsed.errExample) parsed.errExample = { lang: 'json', text: '' }
    parsed.errExample.text = v
  },
})

function syncParsed() {
  const data = parseApidoc(props.content || '')
  Object.assign(parsed, data)
  originalSerialized.value = serializeApidoc(parsed)
  loading.value = false
}

onMounted(syncParsed)
watch(() => props.content, syncParsed)

function addRow(key, colCount = 3) {
  if (!parsed[key]) {
    const headers = {
      basic: ['字段名', '值', '说明'],
      urlParams: ['参数名', '值', '说明'],
      headers: ['字段名', '值', '说明'],
      reqType: ['类型', '说明'],
      reqBody: ['参数名', '必填', '类型', '说明', '生成规则'],
      respHeader: ['字段名', '值', '说明'],
      respType: ['类型', '说明'],
      respBody: ['参数路径', '类型', '说明'],
      errType: ['类型', '说明'],
      errBody: ['参数路径', '类型', '说明'],
      errStatus: ['场景', 'code', 'msg'],
    }[key] || ['字段', '值', '说明']
    parsed[key] = { header: headers, rows: [] }
  }
  // 行长度与列数一致，避免序列化后表格行列数不匹配
  const row = colCount === 5 ? ['','','','',''] : colCount === 2 ? ['',''] : ['','','']
  parsed[key].rows.push(row)
}

function removeRow(key, idx) {
  if (parsed[key]?.rows) parsed[key].rows.splice(idx, 1)
}

// 写回 markdown：表格编辑直接绑定在 parsed 行数组上，此处直接序列化
async function onSave() {
  saving.value = true
  try {
    const md = serializeApidoc(parsed)
    await emit('save', { path: props.path, content: md })
    ElMessage.success('已保存到磁盘')
    originalSerialized.value = md
  } finally {
    saving.value = false
  }
}

defineExpose({ save: onSave, isDirty: computed(() => false) })
</script>

<style scoped>
.apidoc-view {
  display: flex; flex-direction: column;
  height: 100%; min-height: 0;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
  overflow: hidden;
  background: var(--bg-surface);
}
.ad-toolbar {
  display: flex; align-items: center; justify-content: space-between;
  padding: 8px 12px;
  border-bottom: 1px solid var(--color-border);
  background: rgba(2, 6, 23, 0.5);
  flex-shrink: 0;
  flex-wrap: wrap;
  gap: 6px;
}
.apidoc-view.is-light .ad-toolbar { background: rgba(248, 250, 252, 0.7); }
.toolbar-info { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--color-text-3); flex: 1; }
.toolbar-info .el-icon { color: var(--color-primary); }
.toolbar-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }

.ad-body { flex: 1; min-height: 0; display: flex; gap: 0; overflow: hidden; }
.ad-main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.left-scroll { flex: 1; min-height: 0; overflow: auto; padding: 12px 16px; }

.card {
  background: var(--bg-base, #020617);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  padding: 12px 14px;
  margin-bottom: 12px;
}
.apidoc-view.is-light .card { background: #ffffff; }
.card-title {
  margin: 0 0 10px;
  font-size: 14px; font-weight: 600;
  color: var(--color-primary);
  border-left: 3px solid var(--color-primary);
  padding-left: 8px;
}
/* 基本信息值列：单行省略，悬停 title 看全文 */
.basic-value {
  font-size: 13px;
  color: var(--color-text);
  padding: 4px 0;
  line-height: 1.5;
  font-family: var(--font-mono);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.sub-info { font-size: 12px; color: var(--color-text-3); margin-bottom: 8px; }

/* 文档子节（5.1.1 正常响应头 等）：按文档原样分块展示 */
.sec-block { margin-bottom: 16px; }
.sec-block:last-child { margin-bottom: 0; }
.sec-title {
  margin: 0 0 8px;
  font-size: 13px; font-weight: 600;
  color: var(--color-text);
}
.sec-title::before {
  content: '';
  display: inline-block;
  width: 3px; height: 11px;
  background: var(--color-primary);
  border-radius: 2px;
  margin-right: 6px;
  opacity: 0.6;
}

/* 示例代码块（请求示例 / 响应示例）：token 配色由全局 hljs-overrides.css 提供 */
.code-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
.code-pre {
  margin: 0;
  padding: 12px;
  overflow: auto;
  max-height: 420px;
  background: rgba(2, 6, 23, 0.6);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: 12px; line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-word;
}
.apidoc-view.is-light .code-pre { background: #f8fafc; }
/* code.hljs 会吃到全局 atom-one-dark 主题深色背景，浅色下变深底深字 — 强制透明 */
.code-pre :deep(code.hljs) { background: transparent !important; padding: 0; border-radius: 0; }
.sub-label { margin-right: 6px; }
.mr-6 { margin-right: 6px; }

.mono { font-family: var(--font-mono); font-size: 12px; }

/* el-table 自适应 */
:deep(.el-table) { font-size: 12.5px; }
:deep(.el-table .cell) { word-break: break-word; }

/* ============================================================
 * 编辑模式表格样式（参考设计稿）：
 * 圆角外框容器 + 仅横向行分隔线 + 浅灰表头
 * ============================================================ */
.is-edit :deep(.el-table) {
  border: 1px solid var(--color-border) !important;
  border-radius: 6px;
  overflow: hidden;
  --el-table-border-color: var(--color-border);
}
/* 去掉 Element Plus 自带的伪元素边线（右侧/底部竖线） */
.is-edit :deep(.el-table::before),
.is-edit :deep(.el-table::after),
.is-edit :deep(.el-table .el-table__inner-wrapper::before),
.is-edit :deep(.el-table .el-table__inner-wrapper::after) { display: none; }
/* 只留横向行分隔线，去掉单元格竖线 */
.is-edit :deep(.el-table .el-table__cell) { border-right: none; }
/* 表头：浅灰底 + 次级文字色 + 常规字重（全局 element-overrides 用了 !important，这里同权重+更高优先级覆盖） */
.is-edit :deep(.el-table th.el-table__cell) {
  background: rgba(148, 163, 184, 0.08) !important;
  color: var(--color-text-3) !important;
  font-weight: 500 !important;
}
.apidoc-view.is-light.is-edit :deep(.el-table th.el-table__cell) { background: #fafafa !important; }
/* 行背景透明 + 悬停浅灰 */
.is-edit :deep(.el-table tr),
.is-edit :deep(.el-table td.el-table__cell) { background: transparent; }
.is-edit :deep(.el-table--enable-row-hover .el-table__body tr:hover > td.el-table__cell) {
  background: rgba(148, 163, 184, 0.07) !important;
}
.apidoc-view.is-light.is-edit :deep(.el-table--enable-row-hover .el-table__body tr:hover > td.el-table__cell) {
  background: #fafafa !important;
}

/* 内联输入框：默认无边框透明（Notion 风格），悬停显浅边框，聚焦显主色边框 */
.is-edit :deep(.el-table .el-input__wrapper),
.is-edit :deep(.el-table .el-select__wrapper) {
  background: transparent;
  box-shadow: none !important;
  transition: box-shadow 0.2s, background-color 0.2s;
}
.is-edit :deep(.el-table .el-input__wrapper:hover),
.is-edit :deep(.el-table .el-select__wrapper:hover) {
  box-shadow: 0 0 0 1px var(--color-border) inset !important;
  background: var(--bg-surface);
}
.is-edit :deep(.el-table .el-input__wrapper.is-focus),
.is-edit :deep(.el-table .el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 1px var(--color-primary) inset !important;
  background: var(--bg-surface);
}

/* 删除按钮：平时灰色，悬停变红（参考设计稿 .btn-delete） */
.is-edit :deep(.el-table .el-button.is-link.el-button--danger) {
  color: var(--color-text-3);
}
.is-edit :deep(.el-table .el-button.is-link.el-button--danger:hover) {
  color: #ef4444;
  background: rgba(239, 68, 68, 0.08);
  border-radius: 4px;
}

/* 添加行按钮：纯文字 + 加号，无背景色、无光晕阴影 */
.is-edit :deep(.el-button.is-link.el-button--primary) {
  padding: 8px 12px;
  background: transparent !important;
  box-shadow: none !important;
}
.is-edit :deep(.el-button.is-link.el-button--primary:hover) {
  background: transparent !important;
  box-shadow: none !important;
  opacity: 0.8;
}

/* el-dialog 全屏弹窗 */
:deep(.postman-dialog) { max-width: 92vw; }
</style>