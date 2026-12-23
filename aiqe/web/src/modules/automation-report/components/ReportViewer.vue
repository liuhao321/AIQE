<!--
  components/ReportViewer.vue
  自封装的 HTML 测试报告查看组件
  - 接收 props.report（来自 /custom-report 接口）
  - 显示：标题 + 汇总 + 状态卡片 + 用例列表
  - 单独的"查看"按钮触发，可嵌入 Dialog 或新窗口
-->
<template>
  <div class="report-viewer" v-if="report">
    <!-- ============================================================
         顶部摘要
         ============================================================ -->
    <div class="rv-header">
      <div class="rv-title">
        <el-icon class="rv-title-icon"><Document /></el-icon>
        <span class="rv-title-text">{{ report.planName }}</span>
        <el-tag size="small" :type="statusTag(report.status).type" effect="dark">
          {{ statusTag(report.status).label }}
        </el-tag>
      </div>
      <div class="rv-subtitle mono">
        报告 ID：<code>{{ report.executionId }}</code>
        <span class="rv-sep">·</span>
        执行时间：{{ report.executionAt }}
        <span class="rv-sep">·</span>
        耗时：{{ report.durationText }}
      </div>
    </div>

    <!-- ============================================================
         统计卡片
         ============================================================ -->
    <div class="rv-stats">
      <div class="rv-stat rv-stat-total">
        <div class="rv-stat-label">用例总数</div>
        <div class="rv-stat-value">{{ report.caseCount }}</div>
      </div>
      <div class="rv-stat rv-stat-pass">
        <div class="rv-stat-label">通过</div>
        <div class="rv-stat-value">{{ report.passedCount }}</div>
        <div class="rv-stat-rate">{{ formatRate(report.passRate) }}</div>
      </div>
      <div class="rv-stat rv-stat-fail">
        <div class="rv-stat-label">失败</div>
        <div class="rv-stat-value">{{ report.failedCount }}</div>
        <div class="rv-stat-rate">{{ formatRate(report.failRate) }}</div>
      </div>
      <div class="rv-stat rv-stat-dur">
        <div class="rv-stat-label">总耗时</div>
        <div class="rv-stat-value">{{ report.durationText }}</div>
      </div>
    </div>

    <!-- ============================================================
         进度条
         ============================================================ -->
    <div class="rv-progress">
      <div class="rv-progress-bar">
        <div class="rv-pass-bar" :style="{ width: rateWidth(report.passRate) }"></div>
        <div class="rv-fail-bar" :style="{ width: rateWidth(report.failRate) }"></div>
      </div>
      <div class="rv-progress-meta mono">
        通过 {{ report.passedCount }} · 失败 {{ report.failedCount }} · 总 {{ report.caseCount }}
      </div>
    </div>

    <!-- ============================================================
         用例明细
         ============================================================ -->
    <div class="rv-cases">
      <div class="rv-section-title">
        <el-icon><List /></el-icon>
        <span>用例明细（{{ visibleCases.length }} / {{ report.cases.length }}）</span>
        <el-checkbox v-if="report.failedCount" v-model="failuresOnly">只看失败和中断</el-checkbox>
        <el-input v-model="search" size="small" placeholder="搜索用例名称" clearable style="max-width: 210px" />
      </div>

      <el-empty
        v-if="!report.cases || report.cases.length === 0"
        description="本次执行未记录到用例结果"
      />

      <el-empty v-else-if="!visibleCases.length" description="没有符合条件的用例" />
      <div v-else class="rv-case-list">
        <div
          v-for="{ c, idx } in visibleCases"
          :key="c.uuid || idx"
          class="rv-case"
          :class="[`rv-case-${c.status}`, { expanded: isCaseExpanded(c, idx) }]"
        >
          <!-- 可点击的用例行 -->
          <div class="rv-case-head" @click="toggleCase(c, idx)">
            <el-icon class="rv-case-chevron"><CaretRight /></el-icon>
            <div class="rv-case-status">
              <el-icon class="rv-case-icon">
                <component :is="statusIcon(c.status)" />
              </el-icon>
              <span class="rv-case-status-label">{{ statusLabel(c.status) }}</span>
            </div>
            <div class="rv-case-name" :title="c.name">
              {{ c.name || '(未命名用例)' }}
            </div>
            <div class="rv-case-dur mono">{{ formatDurationMs(c.durationMs) }}</div>
          </div>

          <!-- 展开的步骤明细 -->
          <div v-if="isCaseExpanded(c, idx)" class="rv-case-detail">
            <div v-if="c.parameters?.length" class="rv-case-params">
              <span
                v-for="p in c.parameters"
                :key="p.name"
                class="rv-param-chip mono"
                :title="`${p.name}=${p.value}`"
              >
                {{ p.name }}={{ p.value }}
              </span>
            </div>

            <div v-if="flatSteps(c).length" class="rv-step-list">
              <div
                v-for="(s, si) in flatSteps(c)"
                :key="si"
                class="rv-step"
                :style="{ paddingLeft: 8 + s.depth * 18 + 'px' }"
              >
                <el-icon class="rv-step-icon" :class="`is-${s.status}`">
                  <component :is="statusIcon(s.status)" />
                </el-icon>
                <span class="rv-step-name" :title="s.name">{{ s.name }}</span>
                <span class="rv-step-dur mono">{{ formatDurationMs(s.durationMs) }}</span>
              </div>
            </div>
            <div v-else class="rv-step-empty">该用例未记录步骤明细</div>

            <div v-if="c.statusDetails?.message || c.statusDetails?.trace" class="rv-case-msg">
              <div class="rv-case-msg-title">失败信息</div>
              <pre v-if="c.statusDetails.message" class="rv-case-msg-body mono">{{ c.statusDetails.message }}</pre>
              <div
                v-if="c.statusDetails.trace"
                class="rv-case-trace-toggle"
                @click="toggleTrace(c, idx)"
              >
                {{ traceVisible(c, idx) ? '收起堆栈' : '展开堆栈' }}
              </div>
              <pre v-if="traceVisible(c, idx)" class="rv-case-msg-body trace mono">{{ c.statusDetails.trace }}</pre>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- ============================================================
         环境信息（折叠）
         ============================================================ -->
    <el-collapse v-if="basicPairs.length || flowItems.length" class="rv-env">
      <el-collapse-item name="env">
        <template #title>
          <span class="rv-env-title">
            <el-icon class="rv-env-title-icon"><Setting /></el-icon>
            环境信息
            <el-tag size="small" effect="plain" type="info" class="rv-env-count">{{ envCountText }}</el-tag>
          </span>
        </template>
        <div class="rv-env-grid">
          <div v-for="kv in basicPairs" :key="kv.key" class="rv-env-row">
            <span class="rv-env-key" :title="kv.key">{{ kv.label }}</span>
            <span class="rv-env-val mono" :title="kv.value">{{ kv.value }}</span>
          </div>
        </div>
        <el-collapse v-if="flowItems.length" class="rv-env-flows">
          <el-collapse-item v-for="f in flowItems" :key="f.key" :name="f.key">
            <template #title>
              <span class="rv-env-flow-head">
                <el-icon class="rv-env-flow-icon"><Connection /></el-icon>
                <span class="rv-env-flow-name">{{ f.title }}</span>
                <span v-if="f.preview" class="rv-env-flow-preview" :title="f.preview">{{ f.preview }}</span>
              </span>
            </template>
            <div class="rv-env-flow-fields">
              <div v-for="field in f.fields" :key="field.key" class="rv-env-flow-row">
                <span class="rv-env-flow-label">{{ field.label }}</span>
                <span class="rv-env-flow-value mono" :class="{ multiline: field.multiline }">{{ field.value || '—' }}</span>
              </div>
            </div>
          </el-collapse-item>
        </el-collapse>
      </el-collapse-item>
    </el-collapse>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import {
  Document,
  List,
  CircleCheck,
  CircleClose,
  Warning,
  Remove,
  QuestionFilled,
  CaretRight,
  Setting,
  Connection,
} from '@element-plus/icons-vue'

const props = defineProps({
  report: { type: Object, default: null },
})

// ---------- 用例展开（步骤明细） ----------
// key 用 uuid，缺失时退化为 idx-前缀键
const expandedKeys = ref(new Set())
const traceKeys = ref(new Set())

// 切换报告数据时清空展开状态
const search = ref('')
const failuresOnly = ref(false)
const visibleCases = computed(() => {
  const query = search.value.trim().toLowerCase()
  return (props.report?.cases || []).map((c, idx) => ({ c, idx })).filter(({ c }) =>
    (!failuresOnly.value || ['failed', 'broken'].includes(c.status)) &&
    (!query || (c.name || '').toLowerCase().includes(query)))
})

watch(() => props.report, () => {
  search.value = ''
  failuresOnly.value = false
  expandedKeys.value = new Set()
  traceKeys.value = new Set()
})

function caseKey(c, idx) {
  return c.uuid || `idx-${idx}`
}
function isCaseExpanded(c, idx) {
  return expandedKeys.value.has(caseKey(c, idx))
}
function toggleCase(c, idx) {
  const k = caseKey(c, idx)
  const next = new Set(expandedKeys.value)
  next.has(k) ? next.delete(k) : next.add(k)
  expandedKeys.value = next
}
function traceVisible(c, idx) {
  return traceKeys.value.has(caseKey(c, idx))
}
function toggleTrace(c, idx) {
  const k = caseKey(c, idx)
  const next = new Set(traceKeys.value)
  next.has(k) ? next.delete(k) : next.add(k)
  traceKeys.value = next
}

/** 将嵌套 steps 树拍平为带缩进层级的列表 */
function flatSteps(c) {
  const out = []
  const walk = (steps, depth) => {
    if (!Array.isArray(steps)) return
    for (const s of steps) {
      out.push({
        name: s?.name || '(未命名步骤)',
        status: s?.status || 'unknown',
        durationMs: s?.durationMs || 0,
        depth,
      })
      walk(s?.steps, depth + 1)
    }
  }
  walk(c?.steps, 0)
  return out
}

// ---------- 环境信息 ----------
// environment.properties 的 plan.* 键转中文展示；plan.flow.N 拆为独立子折叠面板
const ENV_LABELS = {
  'plan.id': '计划 ID',
  'plan.name': '计划名称',
  'plan.environmentKey': '执行环境',
  'plan.executionStrategy': '执行策略',
  'plan.flowCount': '流程数量',
  'plan.priority': '优先级',
}
const STRATEGY_LABELS = { serial: '串行执行', parallel: '并行执行' }
const PRIORITY_LABELS = { high: '高', medium: '中', low: '低' }

const envEntries = computed(() => {
  if (!props.report?.raw?.environment) return []
  return Object.entries(props.report.raw.environment)
})

function formatEnvValue(key, value) {
  const text = String(value ?? '')
  if (key === 'plan.executionStrategy') return STRATEGY_LABELS[text] || text
  if (key === 'plan.priority') return PRIORITY_LABELS[text] || text
  return text
}

/** 除 plan.flow.* 外的基础字段 */
const basicPairs = computed(() =>
  envEntries.value
    .filter(([k]) => !k.startsWith('plan.flow.'))
    .map(([key, value]) => ({
      key,
      label: ENV_LABELS[key] || key,
      value: formatEnvValue(key, value),
    }))
)

/** plan.flow.N[.sub] → 按流程编号分组为独立折叠面板 */
const FLOW_FIELD_LABELS = {
  id: '流程 ID',
  file: '流程文件',
  name: '流程名称',
  priority: '优先级',
  tags: '标签',
  description: '描述',
  sourceFlowId: '来源流程 ID',
  sourceFlowFile: '来源流程文件',
  sourceFlowName: '来源流程',
}

const flowItems = computed(() => {
  const groups = new Map()
  for (const [key, value] of envEntries.value) {
    const m = key.match(/^plan\.flow\.(\d+)(?:\.(.+))?$/)
    if (!m) continue
    const idx = parseInt(m[1], 10)
    if (!groups.has(idx)) groups.set(idx, [])
    groups.get(idx).push({ key, sub: m[2] || '', value: String(value ?? '') })
  }
  return [...groups.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([idx, fields]) => {
      // 流程名称排最前，便于快速识别
      fields.sort((a, b) => {
        const order = (s) => (s === 'name' ? 0 : s === 'priority' ? 1 : 2)
        return order(a.sub) - order(b.sub)
      })
      const nameField = fields.find((f) => f.sub === 'name')
      return {
        key: `plan.flow.${idx}`,
        title: `流程 ${idx + 1}`,
        preview: nameField?.value || '',
        fields: fields.map((f) => ({
          key: f.key,
          label: f.sub ? (FLOW_FIELD_LABELS[f.sub] || f.sub) : '流程内容',
          value: f.sub === 'priority' ? (PRIORITY_LABELS[f.value] || f.value) : f.value,
          multiline: f.value.includes('\n'),
        })),
      }
    })
})

const envCountText = computed(() => {
  const base = `${basicPairs.value.length} 项`
  return flowItems.value.length ? `${base} · ${flowItems.value.length} 个流程` : base
})

function statusTag(s) {
  switch (s) {
    case 'passed': return { type: 'success', label: '全部通过' }
    case 'broken': return { type: 'danger',  label: '执行中断' }
    case 'mixed':  return { type: 'warning', label: '部分通过' }
    default:       return { type: 'info',    label: '未知' }
  }
}

function statusIcon(s) {
  switch (s) {
    case 'passed': return CircleCheck
    case 'failed':
    case 'broken': return CircleClose
    case 'skipped': return Remove
    default: return QuestionFilled
  }
}

function statusLabel(s) {
  switch (s) {
    case 'passed': return '通过'
    case 'failed': return '失败'
    case 'broken': return '中断'
    case 'skipped': return '跳过'
    default: return s || '未知'
  }
}

function formatRate(r) {
  if (r === null || r === undefined) return '0%'
  return `${(r * 100).toFixed(1)}%`
}

function rateWidth(r) {
  if (!r || r < 0) return '0%'
  return `${(r * 100).toFixed(2)}%`
}

function formatDurationMs(ms) {
  if (!ms || ms <= 0) return '0ms'
  if (ms < 1000) return `${ms}ms`
  const s = ms / 1000
  if (s < 60) return `${s.toFixed(2)}s`
  const total = Math.round(s)
  const m = Math.floor(total / 60)
  const rest = total - m * 60
  return `${m}m${rest}s`
}
</script>

<style scoped>
.report-viewer {
  display: flex;
  flex-direction: column;
  gap: 16px;
  color: var(--color-text);
}

.rv-header {
  padding: 16px 20px;
  border-radius: 8px;
  background: linear-gradient(135deg, rgba(0, 212, 255, 0.08), rgba(168, 85, 247, 0.05));
  border: 1px solid var(--color-border);
}
.rv-title {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 18px;
  font-weight: 600;
}
.rv-title-icon { color: var(--color-primary); font-size: 22px; }
.rv-title-text { color: var(--color-text); }
.rv-subtitle {
  margin-top: 8px;
  font-size: 12px;
  color: var(--color-text-2);
}
.rv-subtitle code {
  background: rgba(148, 163, 184, 0.15);
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 11px;
}
.rv-sep { margin: 0 6px; color: var(--color-text-3); }

.rv-stats {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}
.rv-stat {
  padding: 14px 16px;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: var(--bg-surface);
  position: relative;
}
.rv-stat-label { font-size: 12px; color: var(--color-text-3); }
.rv-stat-value { font-size: 24px; font-weight: 700; margin-top: 4px; }
.rv-stat-rate  { font-size: 11px; color: var(--color-text-3); margin-top: 2px; }
.rv-stat-total .rv-stat-value { color: var(--color-text); }
.rv-stat-pass  .rv-stat-value { color: var(--color-accent); }
.rv-stat-fail  .rv-stat-value { color: var(--color-danger); }
.rv-stat-dur   .rv-stat-value { color: var(--color-primary); }

.rv-progress {
  padding: 14px 20px;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: var(--bg-surface);
}
.rv-progress-bar {
  display: flex;
  height: 10px;
  border-radius: 5px;
  overflow: hidden;
  background: rgba(148, 163, 184, 0.2);
}
.rv-pass-bar { background: linear-gradient(90deg, #10b981, #34d399); }
.rv-fail-bar { background: linear-gradient(90deg, #f43f5e, #fb7185); }
.rv-progress-meta {
  margin-top: 8px;
  font-size: 12px;
  color: var(--color-text-2);
}

.rv-cases {
  padding: 16px 20px;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: var(--bg-surface);
}
.rv-section-title {
  flex-wrap: wrap;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
  margin-bottom: 12px;
  color: var(--color-text);
}
.rv-case-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 320px;
  overflow-y: auto;
}
.rv-case {
  padding: 10px 12px;
  border-radius: 6px;
  border: 1px solid var(--color-border);
  background: var(--bg-surface-2);
  transition: border-color 0.15s;
}
.rv-case.expanded { border-color: var(--color-border-glow); }
.rv-case-head {
  display: grid;
  grid-template-columns: 14px 92px 1fr 80px;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}
.rv-case-chevron {
  color: var(--color-text-4);
  font-size: 12px;
  transition: transform 0.15s;
}
.rv-case.expanded .rv-case-chevron { transform: rotate(90deg); }
.rv-case-head:hover .rv-case-name { color: var(--color-primary); }
.rv-case-status { display: flex; align-items: center; gap: 4px; font-size: 12px; }
.rv-case-name {
  font-size: 13px;
  color: var(--color-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.rv-case-dur { text-align: right; font-size: 12px; color: var(--color-text-3); }

/* ===== 用例展开明细 ===== */
.rv-case-detail {
  margin-top: 10px;
  padding: 10px 12px;
  border-top: 1px dashed var(--color-border);
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.rv-case-params { display: flex; flex-wrap: wrap; gap: 6px; }
.rv-param-chip {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 4px;
  background: rgba(148, 163, 184, 0.15);
  color: var(--color-text-2);
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.rv-step-list { display: flex; flex-direction: column; gap: 2px; }
.rv-step {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  padding: 4px 8px;
  border-radius: 4px;
}
.rv-step:hover { background: var(--bg-hover); }
.rv-step-icon { font-size: 13px; flex-shrink: 0; }
.rv-step-icon.is-passed { color: var(--color-accent); }
.rv-step-icon.is-failed, .rv-step-icon.is-broken { color: var(--color-danger); }
.rv-step-icon.is-skipped, .rv-step-icon.is-unknown { color: var(--color-text-4); }
.rv-step-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-2);
}
.rv-step-dur { font-size: 11px; color: var(--color-text-4); flex-shrink: 0; }
.rv-step-empty { font-size: 12px; color: var(--color-text-4); }
.rv-case-msg-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-danger);
  margin-bottom: 6px;
}
.rv-case-msg-body {
  margin: 0;
  padding: 10px 12px;
  border-radius: 6px;
  background: rgba(2, 6, 23, 0.55);
  border: 1px solid var(--color-border);
  color: #fca5a5;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 220px;
  overflow-y: auto;
}
.rv-case-msg-body.trace { color: var(--color-text-2); max-height: 300px; }
.rv-case-trace-toggle {
  margin-top: 6px;
  font-size: 12px;
  color: var(--color-primary);
  cursor: pointer;
  user-select: none;
}
.rv-case-trace-toggle:hover { text-decoration: underline; }

/* 浅色主题：失败信息区改为浅底深红字（覆盖全局强制黑字） */
html[data-theme="light"] .rv-case-msg-body {
  background: rgba(244, 63, 94, 0.06);
  color: #b91c1c;
  -webkit-text-fill-color: #b91c1c;
}
html[data-theme="light"] .rv-case-msg-body.trace {
  color: #45526b;
  -webkit-text-fill-color: #45526b;
}

.rv-case-pass .rv-case-icon, .rv-case-pass .rv-case-status { color: var(--color-accent); }
.rv-case-fail .rv-case-icon, .rv-case-fail .rv-case-status,
.rv-case-broken .rv-case-icon, .rv-case-broken .rv-case-status { color: var(--color-danger); }
.rv-case-skipped .rv-case-icon, .rv-case-skipped .rv-case-status { color: var(--color-text-4); }
.rv-case-pass { border-left: 3px solid var(--color-accent); }
.rv-case-fail, .rv-case-broken { border-left: 3px solid var(--color-danger); }
.rv-case-skipped { border-left: 3px solid var(--color-text-4); }

.rv-env {
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: var(--bg-surface);
  overflow: hidden;
}
/* 折叠面板头部：与页面卡片风格一致（标题行 + 计数 + 主题色 hover） */
.rv-env :deep(.el-collapse-item__header) {
  height: 44px;
  padding: 0 14px;
  background: linear-gradient(90deg, rgba(0, 212, 255, 0.06), transparent 60%);
  border-bottom: 1px solid var(--color-border);
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text);
  transition: color 0.15s;
}
.rv-env :deep(.el-collapse-item__header:hover) { color: var(--color-primary); }
.rv-env :deep(.el-collapse-item__header.is-active) { color: var(--color-primary); }
.rv-env :deep(.el-collapse-item__arrow) { color: var(--color-text-3); font-size: 14px; }
.rv-env :deep(.el-collapse-item__wrap) {
  background: var(--bg-surface-2);
  border-bottom: none;
}
.rv-env :deep(.el-collapse-item__content) { padding: 12px 16px; color: var(--color-text); }
.rv-env-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
}
.rv-env-title-icon { color: var(--color-primary); font-size: 15px; }
.rv-env-count { margin-left: 4px; }
.rv-env-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 4px 24px;
}
.rv-env-row {
  display: flex;
  gap: 10px;
  font-size: 12px;
  align-items: baseline;
  padding: 3px 0;
  min-width: 0;
}
.rv-env-key {
  color: var(--color-primary);
  flex-shrink: 0;
  width: 110px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.rv-env-val {
  color: var(--color-text);
  word-break: break-all;
  flex: 1;
  min-width: 0;
}

/* ===== 流程子折叠面板（plan.flow.N） ===== */
.rv-env-flows {
  margin-top: 12px;
  border-top: 1px dashed var(--color-border);
  padding-top: 12px;
}
.rv-env-flows :deep(.el-collapse-item) {
  margin-bottom: 8px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  overflow: hidden;
  background: var(--bg-surface);
}
.rv-env-flows :deep(.el-collapse-item:last-child) { margin-bottom: 0; }
.rv-env-flows :deep(.el-collapse-item__header) {
  height: 36px;
  padding: 0 12px;
  background: rgba(148, 163, 184, 0.08);
  border-bottom: 1px solid transparent;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text);
  transition: color 0.15s;
}
.rv-env-flows :deep(.el-collapse-item__header:hover) { color: var(--color-primary); }
.rv-env-flows :deep(.el-collapse-item__header.is-active) {
  color: var(--color-primary);
  border-bottom-color: var(--color-border);
}
.rv-env-flows :deep(.el-collapse-item__arrow) { color: var(--color-text-3); font-size: 13px; }
.rv-env-flows :deep(.el-collapse-item__wrap) {
  background: var(--bg-surface-2);
  border-bottom: none;
}
.rv-env-flows :deep(.el-collapse-item__content) { padding: 10px 12px; color: var(--color-text); }
.rv-env-flow-head {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  max-width: 100%;
}
.rv-env-flow-icon { color: var(--color-primary); font-size: 14px; flex-shrink: 0; }
.rv-env-flow-name { flex-shrink: 0; }
.rv-env-flow-preview {
  color: var(--color-text-3);
  font-size: 11px;
  font-weight: 400;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}
.rv-env-flow-fields {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.rv-env-flow-row {
  display: flex;
  align-items: baseline;
  gap: 10px;
  font-size: 12px;
  padding: 3px 0;
  min-width: 0;
}
.rv-env-flow-label {
  color: var(--color-primary);
  flex-shrink: 0;
  width: 96px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.rv-env-flow-value {
  color: var(--color-text);
  word-break: break-all;
  flex: 1;
  min-width: 0;
}
.rv-env-flow-value.multiline {
  white-space: pre-wrap;
  line-height: 1.7;
}
/* 浅色主题下保证流程字段值颜色正确（覆盖全局黑字规则的特殊场景） */
html[data-theme="light"] .rv-env-flow-value {
  color: #1e293b;
  -webkit-text-fill-color: #1e293b;
}
html[data-theme="light"] .rv-env-flow-label {
  color: var(--color-primary);
  -webkit-text-fill-color: var(--color-primary);
}
</style>
