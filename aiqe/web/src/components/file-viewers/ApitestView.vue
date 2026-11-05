<template>
  <div class="apitest-view" :class="{ 'is-light': isLight }">
    <div class="at-toolbar">
      <span class="toolbar-info">
        <el-icon><Document /></el-icon>
        <span>接口用例 · 共 {{ cases.length }} 个用例</span>
        <el-tag size="small" effect="plain" type="warning">convert: apitest</el-tag>
        <span v-if="runSummary" class="run-summary" :class="runSummaryClass">
          {{ runSummaryText }}
        </span>
      </span>
      <div class="toolbar-actions">
        <SyncToAutomationButton
          :md-path="path"
          source-type="apitest"
          :case-data="selectedCase"
        />
        <el-button size="small" :icon="Plus" @click="addCase">新增用例</el-button>
        <!-- 执行全部：暂时隐藏，保留逻辑待后续开放 -->
        <!--
        <el-button
          type="success"
          size="small"
          :icon="VideoPlay"
          :loading="running"
          :disabled="!cases.length"
          @click="runAll"
        >
          执行全部
        </el-button>
        -->
        <el-button type="primary" size="small" :icon="Check" :loading="saving" @click="onSave">
          保存到磁盘
        </el-button>
      </div>
    </div>

    <div class="at-body">
      <!-- 左：用例列表 -->
      <aside class="at-left">
        <div class="left-search">
          <el-input v-model="keyword" placeholder="搜索用例..." size="small" clearable>
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
        </div>
        <ul class="case-list">
          <li
            v-for="(c, idx) in filteredCases"
            :key="c.id + idx"
            :class="{ active: selectedIdx === idx }"
            @click="selectedIdx = idx"
          >
            <span class="case-title">{{ c.title }}</span>
            <span class="case-id">{{ c.id }}</span>
            <span
              v-if="results[c.id]"
              class="case-status"
              :class="results[c.id].status"
              :title="`HTTP ${results[c.id].statusCode} · ${results[c.id].elapsed}ms`"
            >
              <el-icon v-if="results[c.id].status === 'pass'"><Check /></el-icon>
              <el-icon v-else-if="results[c.id].status === 'fail'"><Close /></el-icon>
              <el-icon v-else><Loading /></el-icon>
            </span>
            <SyncToAutomationButton
              class="row-sync"
              :md-path="path"
              source-type="apitest"
              :case-data="c"
              :icon-only="true"
              type="warning"
            />
          </li>
          <el-empty v-if="!filteredCases.length" description="无匹配用例" :image-size="60" />
        </ul>
      </aside>

      <!-- 右：详情 -->
      <main class="at-right">
        <div v-if="!selectedCase" class="placeholder">
          <el-empty description="从左侧选择一个用例查看详情" />
        </div>
        <div v-else class="case-detail">
          <h2 class="detail-title">
            <span class="title-badge mono">{{ selectedCase.id }}</span>
            <span class="title-text">{{ selectedCase.title }}</span>
            <el-tag
              v-if="results[selectedCase.id]"
              :type="results[selectedCase.id].status === 'pass' ? 'success' : 'danger'"
              size="small"
              effect="dark"
            >
              {{ results[selectedCase.id].status === 'pass' ? '通过' : '失败' }}
              · HTTP {{ results[selectedCase.id].statusCode }}
              · {{ results[selectedCase.id].elapsed }}ms
            </el-tag>
            <el-tooltip content="删除用例" placement="top">
              <el-button class="del-case" size="small" link type="danger" :icon="Delete" @click="delCase" />
            </el-tooltip>
          </h2>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">用例信息</h3>
            </div>
            <div class="card-body">
              <div class="form-row" v-for="(r, i) in (selectedCase.info?.rows || [])" :key="i">
                <label class="form-label">{{ r[0] }}</label>
                <div class="form-content">
                  <span v-if="r[0] === '用例编号'" class="form-readonly mono">{{ r[1] || '待生成' }}</span>
                  <el-select
                    v-else-if="r[0] === '优先级'"
                    :model-value="r[1]"
                    class="prio-select"
                    @update:model-value="v => setInfoCell(selectedCase, i, v)"
                  >
                    <el-option v-for="p in ['P0', 'P1', 'P2', 'P3']" :key="p" :label="p" :value="p" />
                  </el-select>
                  <el-input
                    v-else
                    :model-value="r[1]"
                    @update:model-value="v => setInfoCell(selectedCase, i, v)"
                  />
                </div>
              </div>
              <div v-if="!selectedCase.info?.rows?.length" class="empty-hint">暂无用例信息</div>
            </div>
          </section>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">请求信息</h3>
              <el-button size="small" link type="primary" :icon="Plus" @click="addRow(selectedCase, 'request', 2, ['项目', '内容'])">添加行</el-button>
            </div>
            <div class="card-body">
              <el-table :data="selectedCase.request?.rows || []" size="small">
                <el-table-column label="项目" width="200">
                  <template #default="{ row }">
                    <el-input :model-value="row[0]" @update:model-value="v => (row[0] = v)" />
                  </template>
                </el-table-column>
                <el-table-column label="内容">
                  <template #default="{ row }">
                    <el-input :model-value="row[1]" @update:model-value="v => (row[1] = v)" />
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="44" align="center">
                  <template #default="{ $index }">
                    <el-button class="row-del" size="small" type="danger" link :icon="Delete" @click="delRow(selectedCase.request, $index)" />
                  </template>
                </el-table-column>
              </el-table>
              <div v-if="!selectedCase.request?.rows?.length" class="empty-hint">暂无数据，点击右上角「添加行」</div>
            </div>
          </section>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">请求头</h3>
              <el-button size="small" link type="primary" :icon="Plus" @click="addRow(selectedCase, 'headers', 3, ['参数名', '值', '说明'])">添加行</el-button>
            </div>
            <div class="card-body">
              <el-table :data="selectedCase.headers?.rows || []" size="small">
                <el-table-column label="参数名" width="200">
                  <template #default="{ row }">
                    <el-input :model-value="row[0]" @update:model-value="v => (row[0] = v)" />
                  </template>
                </el-table-column>
                <el-table-column label="值">
                  <template #default="{ row }">
                    <el-input :model-value="row[1]" @update:model-value="v => (row[1] = v)" />
                  </template>
                </el-table-column>
                <el-table-column label="说明">
                  <template #default="{ row }">
                    <el-input :model-value="row[2]" @update:model-value="v => (row[2] = v)" />
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="44" align="center">
                  <template #default="{ $index }">
                    <el-button class="row-del" size="small" type="danger" link :icon="Delete" @click="delRow(selectedCase.headers, $index)" />
                  </template>
                </el-table-column>
              </el-table>
              <div v-if="!selectedCase.headers?.rows?.length" class="empty-hint">暂无数据，点击右上角「添加行」</div>
            </div>
          </section>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">URL 参数</h3>
              <el-button size="small" link type="primary" :icon="Plus" @click="addRow(selectedCase, 'urlParams', 3, ['参数名', '值', '说明'])">添加行</el-button>
            </div>
            <div class="card-body">
              <el-table :data="selectedCase.urlParams?.rows || []" size="small">
                <el-table-column label="参数名" width="200">
                  <template #default="{ row }">
                    <el-input :model-value="row[0]" @update:model-value="v => (row[0] = v)" />
                  </template>
                </el-table-column>
                <el-table-column label="值">
                  <template #default="{ row }">
                    <el-input :model-value="row[1]" @update:model-value="v => (row[1] = v)" />
                  </template>
                </el-table-column>
                <el-table-column label="说明">
                  <template #default="{ row }">
                    <el-input :model-value="row[2]" @update:model-value="v => (row[2] = v)" />
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="44" align="center">
                  <template #default="{ $index }">
                    <el-button class="row-del" size="small" type="danger" link :icon="Delete" @click="delRow(selectedCase.urlParams, $index)" />
                  </template>
                </el-table-column>
              </el-table>
              <div v-if="!selectedCase.urlParams?.rows?.length" class="empty-hint">暂无数据，点击右上角「添加行」</div>
            </div>
          </section>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">请求体参数</h3>
              <div class="body-mode-actions">
                <el-button size="small" link type="primary" @click="toggleBodyMode">
                  {{ typeof selectedCase.bodyRaw === 'string' ? '切换为表格' : '切换为 JSON' }}
                </el-button>
                <el-button
                  v-if="typeof selectedCase.bodyRaw !== 'string'"
                  size="small"
                  link
                  type="primary"
                  :icon="Plus"
                  @click="addRow(selectedCase, 'body', 3, ['参数名', '值', '说明'])"
                >添加行</el-button>
              </div>
            </div>
            <div class="card-body">
              <!-- JSON 模式：原始 JSON 编辑器（支持嵌套结构） -->
              <template v-if="typeof selectedCase.bodyRaw === 'string'">
                <el-input
                  v-model="selectedCase.bodyRaw"
                  type="textarea"
                  :rows="10"
                  class="body-json"
                  spellcheck="false"
                  placeholder='{"key": "value", "list": [1, 2, 3]}'
                />
                <div v-if="jsonBodyError" class="json-error mono">{{ jsonBodyError }}</div>
              </template>
              <!-- 表格模式：参数名/值/说明 -->
              <template v-else>
                <el-table :data="selectedCase.body?.rows || []" size="small">
                  <el-table-column label="参数名" width="200">
                    <template #default="{ row }">
                      <el-input :model-value="row[0]" @update:model-value="v => (row[0] = v)" />
                    </template>
                  </el-table-column>
                  <el-table-column label="值">
                    <template #default="{ row }">
                      <el-input :model-value="row[1]" @update:model-value="v => (row[1] = v)" />
                    </template>
                  </el-table-column>
                  <el-table-column label="说明">
                    <template #default="{ row }">
                      <el-input :model-value="row[2]" @update:model-value="v => (row[2] = v)" />
                    </template>
                  </el-table-column>
                  <el-table-column label="操作" width="44" align="center">
                    <template #default="{ $index }">
                      <el-button class="row-del" size="small" type="danger" link :icon="Delete" @click="delRow(selectedCase.body, $index)" />
                    </template>
                  </el-table-column>
                </el-table>
                <div v-if="!selectedCase.body?.rows?.length" class="empty-hint">暂无数据，点击右上角「添加行」，或切换为 JSON</div>
              </template>
            </div>
          </section>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">预期结果</h3>
              <el-button size="small" link type="primary" :icon="Plus" @click="addExpected">添加预期</el-button>
            </div>
            <div class="card-body">
              <ul class="edit-list">
                <li v-for="(item, i) in selectedCase.expected" :key="i" class="edit-row">
                  <span class="row-no dot">·</span>
                  <el-input
                    v-model="item.text"
                    type="textarea"
                    :autosize="{ minRows: 1, maxRows: 4 }"
                    placeholder="预期结果描述"
                  />
                  <el-button class="row-del" size="small" type="danger" link :icon="Delete" @click="removeExpected(i)" />
                </li>
                <li v-if="!selectedCase.expected || !selectedCase.expected.length" class="empty-hint">
                  暂无预期结果，点击右上角「添加预期」
                </li>
              </ul>
            </div>
          </section>

          <!-- 本次执行响应 -->
          <section class="card" v-if="results[selectedCase.id] && results[selectedCase.id].body">
            <div class="card-head"><h3 class="card-title">本次响应</h3></div>
            <div class="card-body">
              <pre class="mono response-body">{{ formatJson(results[selectedCase.id].body) }}</pre>
            </div>
          </section>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, defineProps, defineEmits, defineExpose } from 'vue'
import { Document, Check, Search, VideoPlay, Close, Loading, Plus, Delete } from '@element-plus/icons-vue'
import { useThemeStore } from '../../stores/theme.js'
import { useAuthStore } from '../../stores/auth.js'
import { ElMessage, ElMessageBox } from 'element-plus'
import { parseApitest, serializeApitest } from '../../utils/mdSections.js'
import SyncToAutomationButton from '../../modules/manual-testcase-sync/components/SyncToAutomationButton.vue'

const props = defineProps({
  path: { type: String, required: true },
  content: { type: String, default: '' },
})
const emit = defineEmits(['save'])

const theme = useThemeStore()
const auth = useAuthStore()
const isLight = computed(() => theme.mode === 'light')

const cases = ref([])
const keyword = ref('')
const selectedIdx = ref(0)
const saving = ref(false)

// 执行结果：{caseId: { status: 'pass'|'fail'|'pending', statusCode, elapsed, body }}
const results = ref({})
const running = ref(false)

const filteredCases = computed(() => {
  if (!keyword.value) return cases.value
  const k = keyword.value.toLowerCase()
  return cases.value.filter(c =>
    c.title.toLowerCase().includes(k) || c.id.toLowerCase().includes(k)
  )
})

const selectedCase = computed(() => filteredCases.value[selectedIdx.value] || null)

const runSummary = computed(() => {
  const ids = Object.keys(results.value)
  if (!ids.length) return null
  let pass = 0, fail = 0, pending = 0
  for (const id of ids) {
    const r = results.value[id]
    if (r.status === 'pass') pass++
    else if (r.status === 'fail') fail++
    else pending++
  }
  return { pass, fail, pending, total: ids.length }
})

const runSummaryText = computed(() => {
  if (!runSummary.value) return ''
  const { pass, fail, pending, total } = runSummary.value
  if (pending > 0) return `执行中 ${pending}/${total}`
  return `通过 ${pass} · 失败 ${fail} · 总 ${total}`
})

const runSummaryClass = computed(() => {
  if (!runSummary.value) return ''
  const { fail, pending } = runSummary.value
  if (pending > 0) return 'is-pending'
  if (fail > 0) return 'is-fail'
  return 'is-pass'
})

// === 编辑支持 ===
// 用例编号为只读展示（由文档解析得到，不支持手动编辑）

/** 编辑用例信息表第 idx 行的内容列 */
function setInfoCell(c, idx, val) {
  const tbl = c?.info
  if (!tbl?.rows || !tbl.rows[idx]) return
  tbl.rows[idx][1] = val
}

function addExpected() {
  const c = selectedCase.value
  if (!c) return
  if (!Array.isArray(c.expected)) c.expected = []
  c.expected.push({ text: '' })
}
function removeExpected(i) {
  selectedCase.value?.expected?.splice(i, 1)
}

/* ---------- 行级增删（请求信息/请求头/URL参数/请求体参数） ---------- */
function addRow(c, key, cols, header) {
  if (!c) return
  if (!c[key]) c[key] = { header: header || [], rows: [] }
  if (!Array.isArray(c[key].rows)) c[key].rows = []
  c[key].rows.push(new Array(cols).fill(''))
}
function delRow(tbl, i) {
  tbl?.rows?.splice(i, 1)
}

/* ---------- 请求体：表格 / JSON 双模式 ---------- */
const jsonBodyError = computed(() => {
  const raw = selectedCase.value?.bodyRaw
  if (typeof raw !== 'string' || !raw.trim()) return ''
  try { JSON.parse(raw); return '' } catch (e) { return `JSON 语法错误：${e.message}` }
})

function toggleBodyMode() {
  const c = selectedCase.value
  if (!c) return
  if (typeof c.bodyRaw !== 'string') {
    // 表格 → JSON：把现有表格行转成 JSON（无内容则给空对象骨架）
    c.bodyRaw = _buildBody(c.body?.rows) || '{\n  "key": "value"\n}'
  } else {
    // JSON → 表格：展平一层键值；解析失败则留在 JSON 模式并提示
    try {
      const obj = JSON.parse(c.bodyRaw)
      const rows = Object.entries(obj).map(([k, v]) => [
        k,
        typeof v === 'string' ? v : JSON.stringify(v),
        '',
      ])
      c.body = { header: ['参数名', '值', '说明'], rows }
      delete c.bodyRaw
    } catch {
      ElMessage.warning('JSON 格式有误，无法转为表格')
    }
  }
}

/* ---------- 用例级增删 ---------- */
function addCase() {
  const c = {
    id: `case_${Date.now().toString(36)}`,
    title: '新用例',
    info: {
      header: ['字段', '内容'],
      rows: [['用例编号', ''], ['测试标题', '新用例'], ['前置条件', ''], ['优先级', 'P1']],
    },
    request: { header: ['项目', '内容'], rows: [['请求URL', '']] },
    headers: { header: ['参数名', '值', '说明'], rows: [] },
    urlParams: { header: ['参数名', '值', '说明'], rows: [] },
    body: { header: ['参数名', '值', '说明'], rows: [] },
    expected: [],
  }
  cases.value.push(c)
  keyword.value = ''
  selectedIdx.value = cases.value.length - 1
}
async function delCase() {
  const c = selectedCase.value
  if (!c) return
  try {
    await ElMessageBox.confirm(`确定删除用例「${c.title}」？删除后需点击「保存到磁盘」写回文件。`, '删除用例', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  const gi = cases.value.indexOf(c)
  if (gi >= 0) cases.value.splice(gi, 1)
  if (selectedIdx.value >= cases.value.length) selectedIdx.value = Math.max(0, cases.value.length - 1)
  ElMessage.success('用例已删除，点击「保存到磁盘」写回文件')
}

function sync() {
  cases.value = parseApitest(props.content || '')
  if (selectedIdx.value >= cases.value.length) selectedIdx.value = 0
  // 重置结果
  results.value = {}
}

onMounted(sync)
watch(() => props.content, sync)

async function onSave() {
  saving.value = true
  try {
    const md = serializeApitest(cases.value)
    await emit('save', { path: props.path, content: md })
  } finally {
    saving.value = false
  }
}

// === 一键执行 ===
function _extractFromRows(rows, label) {
  if (!rows) return ''
  const r = rows.find(x => (x[0] || '').includes(label))
  return r ? (r[1] || '') : ''
}

function _buildBody(bodyRows) {
  if (!bodyRows || !bodyRows.length) return ''
  const obj = {}
  for (const r of bodyRows) {
    if (!r[0]) continue
    // 把 {{xxx}} 当占位符，留原样（让用户替换后保存）
    obj[r[0]] = r[1] || ''
  }
  return JSON.stringify(obj, null, 2)
}

function _buildHeaders(headerRows) {
  const h = {}
  if (headerRows) {
    for (const r of headerRows) if (r[0]) h[r[0]] = r[1] || ''
  }
  return h
}

async function _runOne(c) {
  // 提取 URL/method/headers/body
  const url = _extractFromRows(c.request?.rows, '请求URL')
    || _extractFromRows(c.request?.rows, '请求地址')
    || _extractFromRows(c.request?.rows, 'URL')
  const method = (_extractFromRows(c.request?.rows, '请求方法') || 'GET').toUpperCase()
  if (!url) {
    return { status: 'fail', statusCode: 0, elapsed: 0, body: '缺少请求 URL' }
  }
  const headers = _buildHeaders(c.headers?.rows)
  if (!headers['Authorization'] && auth.token) {
    headers['Authorization'] = `Bearer ${auth.token}`
  }
  if (!headers['Content-Type'] && ['POST','PUT','PATCH'].includes(method)) {
    headers['Content-Type'] = 'application/json'
  }
  // JSON 模式（```json 代码块）原样发送；表格模式展平成对象
  const body = (typeof c.bodyRaw === 'string' && c.bodyRaw.trim())
    ? c.bodyRaw
    : _buildBody(c.body?.rows)
  const t0 = Date.now()
  try {
    const init = { method, headers }
    if (['POST','PUT','PATCH'].includes(method) && body) init.body = body
    const res = await fetch(url, init)
    const elapsed = Date.now() - t0
    const txt = await res.text()
    // 简单判定：2xx → pass
    const ok = res.ok
    return { status: ok ? 'pass' : 'fail', statusCode: res.status, elapsed, body: txt }
  } catch (e) {
    return { status: 'fail', statusCode: 0, elapsed: Date.now() - t0, body: `请求失败：${e.message}` }
  }
}

async function runAll() {
  if (!cases.value.length) return
  running.value = true
  // 初始所有为 pending
  const init = {}
  for (const c of cases.value) init[c.id] = { status: 'pending' }
  results.value = init
  ElMessage.info(`开始执行 ${cases.value.length} 个用例…`)
  try {
    // 串行执行，避免瞬间并发太多请求
    for (const c of cases.value) {
      results.value = { ...results.value, [c.id]: await _runOne(c) }
    }
    const sum = runSummary.value
    ElMessage[sum.fail > 0 ? 'warning' : 'success'](
      `执行完成：${sum.pass} 通过 / ${sum.fail} 失败 / 共 ${sum.total}`
    )
  } finally {
    running.value = false
  }
}

function formatJson(text) {
  if (!text) return ''
  try { return JSON.stringify(JSON.parse(text), null, 2) }
  catch { return text }
}

defineExpose({ save: onSave })
</script>

<style scoped>
.apitest-view {
  display: flex; flex-direction: column;
  height: 100%; min-height: 0;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
  overflow: hidden;
  background: var(--bg-surface);
}
.at-toolbar {
  display: flex; align-items: center; justify-content: space-between;
  padding: 8px 12px;
  border-bottom: 1px solid var(--color-border);
  background: rgba(2, 6, 23, 0.5);
  flex-shrink: 0;
}
.apitest-view.is-light .at-toolbar { background: rgba(248, 250, 252, 0.7); }
.toolbar-info { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--color-text-3); }
.run-summary {
  margin-left: 8px;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  font-family: var(--font-mono);
}
.run-summary.is-pass { background: rgba(16, 185, 129, 0.2); color: #10b981; }
.run-summary.is-fail { background: rgba(244, 63, 94, 0.2); color: var(--color-danger, #f43f5e); }
.run-summary.is-pending { background: rgba(251, 191, 36, 0.2); color: #fbbf24; }
.toolbar-actions { display: flex; align-items: center; gap: 8px; }

.at-body { flex: 1; min-height: 0; display: flex; overflow: hidden; }
.at-left {
  width: 300px; flex-shrink: 0;
  border-right: 1px solid var(--color-border);
  display: flex; flex-direction: column;
  overflow: hidden;
}
.left-search { padding: 12px 14px; border-bottom: 1px solid var(--color-border); }
.case-list {
  list-style: none; margin: 0; padding: 0;
  overflow: auto; flex: 1;
}
.case-list li {
  padding: 12px 14px;
  cursor: pointer;
  border-bottom: 1px solid rgba(148, 163, 184, 0.08);
  border-left: 3px solid transparent;
  display: flex; flex-direction: column; gap: 4px;
  position: relative;
  transition: var(--transition);
}
.case-list li:hover { background: rgba(148, 163, 184, 0.06); }
.case-list li.active {
  background: color-mix(in srgb, var(--color-primary) 12%, transparent) !important;
  border-left-color: var(--color-primary);
}
.apitest-view.is-light .case-list li.active {
  background: color-mix(in srgb, var(--color-primary) 8%, #ffffff) !important;
}
.case-list li.active .case-title { color: var(--color-primary); }
.case-title {
  font-size: 13.5px; font-weight: 500; color: var(--color-text);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  padding-right: 56px;
}
.case-id {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--color-text-3);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.case-status {
  position: absolute;
  right: 44px; top: 50%;
  transform: translateY(-50%);
  display: inline-flex; align-items: center; justify-content: center;
  width: 20px; height: 20px;
  border-radius: 50%;
  font-size: 11px;
}
.case-status.pass { background: rgba(16, 185, 129, 0.2); color: #10b981; }
.case-status.fail { background: rgba(244, 63, 94, 0.2); color: var(--color-danger, #f43f5e); }
.case-status.pending { background: rgba(251, 191, 36, 0.2); color: #fbbf24; }
/* 悬停才显示的同步操作图标（参考设计稿 .case-action-icon） */
.row-sync {
  position: absolute;
  right: 12px; top: 50%;
  transform: translateY(-50%);
  padding: 4px !important;
  opacity: 0;
  transition: opacity 0.2s;
}
.case-list li:hover .row-sync { opacity: 1; }

.at-right { flex: 1; min-width: 0; display: flex; flex-direction: column; overflow: hidden; }
.placeholder { flex: 1; display: flex; align-items: center; justify-content: center; }
.case-detail { flex: 1; min-height: 0; overflow: auto; padding: 18px 22px; }
.detail-title {
  display: flex; align-items: center; gap: 12px;
  font-size: 19px; font-weight: 600;
  color: var(--color-text);
  margin: 0 0 18px;
}
/* 删除用例图标：靠右上角、悬停浅红圆底（与 uitest 一致） */
.del-case {
  margin-left: auto;
  width: 24px !important;
  height: 24px !important;
  padding: 0 !important;
  border-radius: 50% !important;
}
.del-case:hover,
.del-case:focus {
  background: rgba(244, 63, 94, 0.12) !important;
  border-radius: 50% !important;
}
/* 用例编号徽章（参考设计稿 .title-badge） */
.title-badge {
  background: var(--color-primary);
  color: #fff;
  padding: 3px 8px;
  border-radius: 4px;
  font-size: 12px;
  line-height: 1.5;
  flex-shrink: 0;
  max-width: 220px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.title-text {
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
/* 卡片：头部带蓝色竖条 + 底部边框分隔（参考设计稿 .card / .card-header） */
.card {
  background: rgba(148, 163, 184, 0.04);
  border: 1px solid var(--color-border);
  border-radius: 8px;
  margin-bottom: 16px;
  overflow: hidden;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
}
.apitest-view.is-light .card { background: #ffffff; }
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--color-border);
}
.card-head .card-title { margin: 0; }
/* 添加行按钮：与 apidoc 编辑页一致（纯文字 + 加号，无背景、无光晕） */
.card-head :deep(.el-button.is-link.el-button--primary) {
  padding: 8px 12px;
  background: transparent !important;
  box-shadow: none !important;
}
.card-head :deep(.el-button.is-link.el-button--primary:hover) {
  background: transparent !important;
  box-shadow: none !important;
  opacity: 0.8;
}
.card-body { padding: 16px 20px; }

/* 表单布局（参考设计稿 .form-row / .form-label / .form-input） */
.form-row { display: flex; align-items: flex-start; margin-bottom: 14px; }
.form-row:last-child { margin-bottom: 0; }
.form-label {
  width: 90px;
  text-align: right;
  padding-right: 14px;
  padding-top: 7px;
  color: var(--color-text-3);
  font-size: 13px;
  flex-shrink: 0;
}
.form-content { flex: 1; max-width: 560px; }
/* 只读字段：灰底、无边框（参考设计稿 .form-input[readonly]） */
.form-readonly {
  display: block;
  padding: 6px 10px;
  background: rgba(148, 163, 184, 0.08);
  color: var(--color-text-3);
  border-radius: 4px;
  font-size: 12.5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.apitest-view.is-light .form-readonly { background: var(--bg-page, #f5f7fa); }
.prio-select { max-width: 200px; width: 100%; }
.no-row { display: flex; align-items: center; gap: 8px; }
.no-label { font-size: 12px; color: var(--color-text-3); flex-shrink: 0; }
.no-value {
  font-family: var(--font-mono);
  font-size: 13px;
  color: var(--color-text);
  padding: 2px 10px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm, 4px);
  background: rgba(148, 163, 184, 0.08);
}
.edit-list {
  list-style: none;
  margin: 0; padding: 0;
  display: flex; flex-direction: column; gap: 8px;
}
.edit-row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}
.row-no {
  font-family: var(--font-mono);
  font-size: 13px;
  color: var(--color-primary);
  min-width: 14px;
  text-align: right;
  line-height: 24px;
  flex-shrink: 0;
}
.empty-hint {
  font-size: 12px;
  color: var(--color-text-4);
  padding: 4px 0;
}
/* 行删除按钮：统一的圆形悬浮效果（表格行与预期结果一致） */
.row-del {
  width: 24px !important;
  height: 24px !important;
  padding: 0 !important;
  border-radius: 50% !important;
  flex-shrink: 0;
  transition: background 0.2s, color 0.2s;
}
.row-del:hover,
.row-del:focus {
  background: rgba(244, 63, 94, 0.12) !important;
  border-radius: 50% !important;
}
/* 请求体 JSON 模式 */
.body-mode-actions { display: flex; align-items: center; gap: 4px; }
.body-json :deep(.el-textarea__inner) {
  font-family: var(--font-mono);
  font-size: 12.5px;
  line-height: 1.7;
}
.json-error {
  margin-top: 8px;
  font-size: 12px;
  color: var(--color-danger, #f43f5e);
}
.card-title {
  margin: 0;
  font-size: 14px; font-weight: 600;
  color: var(--color-text);
  display: flex; align-items: center; gap: 8px;
}
/* 蓝色竖条装饰（参考设计稿 .card-header::before） */
.card-title::before {
  content: "";
  width: 4px; height: 14px;
  background: var(--color-primary);
  border-radius: 2px;
  flex-shrink: 0;
}
.expect-list {
  margin: 0; padding-left: 20px;
  color: var(--color-text);
  font-size: 13px; line-height: 1.8;
}
.response-body {
  margin: 0;
  padding: 10px 12px;
  background: rgba(2, 6, 23, 0.5);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: 12px; line-height: 1.5;
  color: var(--color-text);
  max-height: 280px; overflow: auto;
}
.apitest-view.is-light .response-body { background: #f8fafc; color: #1e293b; }
.mono { font-family: var(--font-mono); font-size: 12.5px; }
</style>