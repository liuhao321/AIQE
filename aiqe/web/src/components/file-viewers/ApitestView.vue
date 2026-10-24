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
            <span class="case-id">{{ c.id }}</span>
            <span class="case-title">{{ c.title }}</span>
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
            <el-tag size="small" effect="dark" type="primary">{{ selectedCase.id }}</el-tag>
            <span>{{ selectedCase.title }}</span>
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
          </h2>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">用例信息</h3>
              <div class="no-row">
                <span class="no-label">用例编号</span>
                <span class="no-value">{{ selectedCase.id || '待生成' }}</span>
              </div>
            </div>
            <el-table :data="renderTable(selectedCase.info)" border size="small">
              <el-table-column prop="k" label="字段" width="160" />
              <el-table-column label="内容">
                <template #default="{ row, $index }">
                  <span v-if="row.k === '用例编号'" class="cell-readonly">{{ row.v }}</span>
                  <el-input
                    v-else
                    :model-value="row.v"
                    size="small"
                    @update:model-value="v => setInfoCell(selectedCase, $index, v)"
                  />
                </template>
              </el-table-column>
            </el-table>
          </section>

          <section class="card" v-if="selectedCase.request">
            <h3 class="card-title">请求信息</h3>
            <el-table :data="renderTable(selectedCase.request)" border size="small">
              <el-table-column prop="k" label="项目" width="160" />
              <el-table-column label="内容">
                <template #default="{ row }">
                  <code class="mono">{{ row.v }}</code>
                </template>
              </el-table-column>
            </el-table>
          </section>

          <section class="card" v-if="selectedCase.headers">
            <h3 class="card-title">请求头</h3>
            <el-table :data="renderTable(selectedCase.headers)" border size="small">
              <el-table-column prop="k" label="参数名" width="160" />
              <el-table-column label="值">
                <template #default="{ row }">
                  <code class="mono">{{ row.v }}</code>
                </template>
              </el-table-column>
              <el-table-column prop="n" label="说明" />
            </el-table>
          </section>

          <section class="card" v-if="selectedCase.urlParams">
            <h3 class="card-title">URL 参数</h3>
            <el-table :data="renderTable(selectedCase.urlParams)" border size="small">
              <el-table-column prop="k" label="参数名" width="160" />
              <el-table-column label="值">
                <template #default="{ row }">
                  <code class="mono">{{ row.v }}</code>
                </template>
              </el-table-column>
              <el-table-column prop="n" label="说明" />
            </el-table>
          </section>

          <section class="card" v-if="selectedCase.body">
            <h3 class="card-title">请求体参数</h3>
            <el-table :data="renderTable(selectedCase.body)" border size="small">
              <el-table-column prop="k" label="参数名" width="160" />
              <el-table-column label="值">
                <template #default="{ row }">
                  <code class="mono">{{ row.v }}</code>
                </template>
              </el-table-column>
              <el-table-column prop="n" label="说明" />
            </el-table>
          </section>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">预期结果</h3>
              <el-button size="small" type="primary" plain :icon="Plus" @click="addExpected">添加预期</el-button>
            </div>
            <ul class="edit-list">
              <li v-for="(item, i) in selectedCase.expected" :key="i" class="edit-row">
                <span class="row-no dot">·</span>
                <el-input
                  v-model="item.text"
                  type="textarea"
                  :autosize="{ minRows: 1, maxRows: 4 }"
                  placeholder="预期结果描述"
                />
                <el-button size="small" type="danger" link :icon="Delete" @click="removeExpected(i)" />
              </li>
              <li v-if="!selectedCase.expected || !selectedCase.expected.length" class="empty-hint">
                暂无预期结果，点击右上角「添加预期」
              </li>
            </ul>
          </section>

          <!-- 本次执行响应 -->
          <section class="card" v-if="results[selectedCase.id] && results[selectedCase.id].body">
            <h3 class="card-title">本次响应</h3>
            <pre class="mono response-body">{{ formatJson(results[selectedCase.id].body) }}</pre>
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
import { ElMessage } from 'element-plus'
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

function renderTable(tbl) {
  if (!tbl) return []
  const header = tbl.header || []
  return (tbl.rows || []).map(row => ({
    k: row[0] || '',
    v: row[1] || '',
    n: row[2] || '',
  }))
}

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
  const body = _buildBody(c.body?.rows)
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
  width: 280px; flex-shrink: 0;
  border-right: 1px solid var(--color-border);
  display: flex; flex-direction: column;
  overflow: hidden;
}
.left-search { padding: 10px 12px; border-bottom: 1px solid var(--color-border); }
.case-list {
  list-style: none; margin: 0; padding: 4px 0;
  overflow: auto; flex: 1;
}
.case-list li {
  padding: 10px 12px;
  cursor: pointer;
  border-bottom: 1px solid rgba(148, 163, 184, 0.08);
  display: flex; flex-direction: column; gap: 4px;
  transition: var(--transition);
}
.case-list li:hover { background: rgba(0, 212, 255, 0.06); }
.case-list li.active {
  background: rgba(0, 212, 255, 0.15) !important;
  border-left: 3px solid var(--color-primary);
}
.case-id {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--color-primary);
}
.case-title {
  font-size: 13px; color: var(--color-text);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.case-status {
  display: inline-flex; align-items: center; justify-content: center;
  width: 20px; height: 20px;
  border-radius: 50%;
  font-size: 11px;
  margin-top: 2px;
}
.case-status.pass { background: rgba(16, 185, 129, 0.2); color: #10b981; }
.case-status.fail { background: rgba(244, 63, 94, 0.2); color: var(--color-danger, #f43f5e); }
.case-status.pending { background: rgba(251, 191, 36, 0.2); color: #fbbf24; }
.row-sync {
  align-self: flex-end;
  margin-top: 4px;
  padding: 0 4px !important;
  font-size: 12px;
}

.at-right { flex: 1; min-width: 0; display: flex; flex-direction: column; overflow: hidden; }
.placeholder { flex: 1; display: flex; align-items: center; justify-content: center; }
.case-detail { flex: 1; min-height: 0; overflow: auto; padding: 14px 18px; }
.detail-title {
  display: flex; align-items: center; gap: 10px;
  font-size: 16px; font-weight: 600;
  color: var(--color-text);
  margin: 0 0 14px;
}
.card {
  background: var(--bg-base, #020617);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  padding: 12px 14px;
  margin-bottom: 12px;
}
.apitest-view.is-light .card { background: #ffffff; }
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.card-head .card-title { margin: 0; border-left: none; padding-left: 0; }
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
.cell-readonly {
  font-size: 13px;
  color: var(--color-text);
  padding: 4px 0;
  line-height: 1.5;
  display: inline-block;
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
.card-title {
  margin: 0 0 10px;
  font-size: 14px; font-weight: 600;
  color: var(--color-primary);
  border-left: 3px solid var(--color-primary);
  padding-left: 8px;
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