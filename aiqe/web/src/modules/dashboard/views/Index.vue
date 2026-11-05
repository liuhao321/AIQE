<template>
  <div class="page-container dashboard-page">
    <!-- 顶部问候 -->
    <div class="welcome-banner">
      <p class="greet-line">
        欢迎回来，<strong>{{ userName }}</strong>！这是 AIQE 测试管理平台，当前显示的是
        <strong class="proj-name">{{ projectName || '当前' }}</strong> 项目的数据。今天也要元气满满一天哦～
      </p>
    </div>

    <!-- 常用功能固定入口 -->
    <section class="quick-card glass-card">
      <div class="quick-header">
        <span class="quick-bar"></span>
        <span class="quick-title">常用功能</span>
      </div>
      <div class="quick-grid">
        <div
          v-for="q in quickEntries"
          :key="q.path"
          class="quick-item"
          @click="goQuick(q.path)"
        >
          <div class="quick-icon-tile" :style="{ background: q.bg, color: q.color }">
            <el-icon :size="20"><component :is="q.icon" /></el-icon>
          </div>
          <div class="quick-label">{{ q.title }}</div>
          <div class="quick-desc">{{ q.desc }}</div>
        </div>
      </div>
    </section>

    <!-- 项目未选择提示 -->
    <div v-if="!projectId" class="empty-tip glass-card">
      <el-icon class="tip-icon"><WarningFilled /></el-icon>
      <div class="tip-text">
        <div class="tip-title">请先选择项目</div>
        <div class="tip-desc">顶部右侧切换 / 创建项目后，数据会按该项目工作空间自动聚合。</div>
      </div>
    </div>

    <template v-else>
      <!-- ============================================================
        块 A：手工测试统计
      ============================================================ -->
      <section class="block-card glass-card">
        <div class="block-header">
          <div class="block-title">
            <el-icon><EditPen /></el-icon>
            <span>手工测试统计</span>
            <span class="block-subtitle">数据源：AI-测试用例 目录</span>
          </div>
          <el-button :icon="Refresh" :loading="loading.manual" @click="reloadAll">刷新</el-button>
        </div>

        <!-- 数字卡片 -->
        <el-row :gutter="16" class="stat-row">
          <el-col :span="6">
            <div class="stat-card">
              <div class="stat-icon primary">
                <el-icon><Document /></el-icon>
              </div>
              <div class="stat-text">
                <div class="stat-value">{{ manual.total }}</div>
                <div class="stat-label">用例总数</div>
              </div>
            </div>
          </el-col>
          <el-col :span="6">
            <div class="stat-card">
              <div class="stat-icon success">
                <el-icon><Star /></el-icon>
              </div>
              <div class="stat-text">
                <div class="stat-value">{{ manual.p0Count }}</div>
                <div class="stat-label">P0 高优先级</div>
              </div>
            </div>
          </el-col>
          <el-col :span="6">
            <div class="stat-card">
              <div class="stat-icon warning">
                <el-icon><Files /></el-icon>
              </div>
              <div class="stat-text">
                <div class="stat-value">{{ manual.moduleCount }}</div>
                <div class="stat-label">覆盖模块数</div>
              </div>
            </div>
          </el-col>
          <el-col :span="6">
            <div class="stat-card">
              <div class="stat-icon info">
                <el-icon><Folder /></el-icon>
              </div>
              <div class="stat-text">
                <div class="stat-value">{{ manual.fileCount }}</div>
                <div class="stat-label">用例文件数</div>
              </div>
            </div>
          </el-col>
        </el-row>

        <!-- 图表 -->
        <el-row :gutter="16" class="chart-row">
          <el-col :span="14">
            <div class="chart-card">
              <div class="chart-title">按模块分布</div>
              <div ref="manualBarEl" class="chart-canvas"></div>
              <div v-if="!manual.byModule.length" class="chart-empty">暂无模块数据</div>
            </div>
          </el-col>
          <el-col :span="10">
            <div class="chart-card">
              <div class="chart-title">按优先级分布</div>
              <div ref="manualPieEl" class="chart-canvas"></div>
              <div v-if="!manual.byPriority.length" class="chart-empty">暂无优先级数据</div>
            </div>
          </el-col>
        </el-row>
      </section>

      <!-- ============================================================
        块 B：自动化测试统计
      ============================================================ -->
      <section class="block-card glass-card">
        <div class="block-header">
          <div class="block-title">
            <el-icon><Cpu /></el-icon>
            <span>自动化测试统计</span>
            <span class="block-subtitle">数据源：AI-自动化测试编排 / 计划 / 报告</span>
          </div>
          <el-button :icon="Refresh" :loading="loading.automation" @click="reloadAll">刷新</el-button>
        </div>

        <!-- 数字卡片 -->
        <el-row :gutter="16" class="stat-row">
          <el-col :span="5">
            <div class="stat-card">
              <div class="stat-icon primary">
                <el-icon><SetUp /></el-icon>
              </div>
              <div class="stat-text">
                <div class="stat-value">{{ automation.orchestrationFiles }}</div>
                <div class="stat-label">编排文件数</div>
              </div>
            </div>
          </el-col>
          <el-col :span="5">
            <div class="stat-card">
              <div class="stat-icon info">
                <el-icon><Tickets /></el-icon>
              </div>
              <div class="stat-text">
                <div class="stat-value">{{ automation.plans }}</div>
                <div class="stat-label">测试计划数</div>
              </div>
            </div>
          </el-col>
          <el-col :span="5">
            <div class="stat-card">
              <div class="stat-icon warning">
                <el-icon><VideoPlay /></el-icon>
              </div>
              <div class="stat-text">
                <div class="stat-value">{{ automation.executions }}</div>
                <div class="stat-label">累计执行次数</div>
              </div>
            </div>
          </el-col>
          <el-col :span="5">
            <div class="stat-card">
              <div class="stat-icon purple">
                <el-icon><List /></el-icon>
              </div>
              <div class="stat-text">
                <div class="stat-value">{{ automation.cases }}</div>
                <div class="stat-label">累计用例数</div>
              </div>
            </div>
          </el-col>
          <el-col :span="4">
            <div class="stat-card">
              <div class="stat-icon" :class="passRateColor(automation.passRate)">
                <el-icon><TrendCharts /></el-icon>
              </div>
              <div class="stat-text">
                <div class="stat-value">{{ formatPercent(automation.passRate) }}</div>
                <div class="stat-label">整体通过率</div>
              </div>
            </div>
          </el-col>
        </el-row>

        <!-- 折线图 -->
        <div class="chart-card chart-card-block">
          <div class="chart-title">
            最近 10 次执行通过率
            <span class="chart-subtitle mono">x: 执行时间 · y: 通过率(%)</span>
          </div>
          <div ref="autoLineEl" class="chart-canvas chart-canvas-line"></div>
          <div v-if="!automation.lastExecutions.length" class="chart-empty">
            暂无执行记录。请在 AI-自动化测试报告 目录下放入 plan-*/YYYYMMDD-HHMMSS/ 子目录（含 total / passed / failed 字段）。
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onBeforeUnmount, nextTick, watch } from 'vue'
import {
  Document, Star, Files, Folder, EditPen, Cpu, Tickets, VideoPlay, List,
  SetUp, TrendCharts, WarningFilled, Refresh,
  FolderOpened, Connection, Calendar,
} from '@element-plus/icons-vue'
import { useRouter } from 'vue-router'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { useAuthStore } from '../../../stores/auth.js'
import { dashboardApi } from '../../../api/dashboard.js'

// ============================================================
// 状态
// ============================================================
const currentStore = useCurrentProjectStore()
const authStore = useAuthStore()
const project = computed(() => currentStore.currentProject)
const projectId = computed(() => project.value?.id || null)
const projectName = computed(() => project.value?.name || '')
const userName = computed(() => authStore.currentUser?.name || authStore.currentUser?.username || '测试同学')

// 常用功能固定入口
const router = useRouter()
const quickEntries = [
  { title: '工作空间', desc: '管理 AI 产出目录与用例文件', icon: FolderOpened, path: '/workspace', color: '#00d4ff', bg: 'rgba(0, 212, 255, 0.12)' },
  { title: 'AI-自动化流程编排', desc: '编辑与调试自动化流', icon: Connection, path: '/workspace/automation-flow-linear', color: '#a855f7', bg: 'rgba(168, 85, 247, 0.12)' },
  { title: 'AI-自动化测试计划', desc: '计划编排与批量执行', icon: Calendar, path: '/workspace/automation-plan', color: '#10b981', bg: 'rgba(16, 185, 129, 0.12)' },
  { title: 'AI-自动化测试报告', desc: '查看历史执行报告', icon: Document, path: '/workspace/automation-report', color: '#fbbf24', bg: 'rgba(251, 191, 36, 0.12)' },
]
function goQuick(path) {
  router.push(path).catch(() => {})
}

const loading = reactive({ manual: false, automation: false })

const manual = reactive({
  total: 0,
  p0Count: 0,
  moduleCount: 0,
  fileCount: 0,
  byModule: [],
  byPriority: [],
})

const automation = reactive({
  orchestrationFiles: 0,
  plans: 0,
  executions: 0,
  cases: 0,
  passedCases: 0,
  failedCases: 0,
  passRate: 0,
  lastExecutions: [],
})

// ECharts 实例
const manualBarEl = ref(null)
const manualPieEl = ref(null)
const autoLineEl = ref(null)
let echartsLib = null
let manualBarChart = null
let manualPieChart = null
let autoLineChart = null

// ============================================================
// 工具
// ============================================================
function formatPercent(rate) {
  if (rate == null || isNaN(rate)) return '0%'
  return (rate * 100).toFixed(1) + '%'
}

function passRateColor(rate) {
  if (rate >= 0.9) return 'success'
  if (rate >= 0.7) return 'warning'
  return 'danger'
}

// ============================================================
// ECharts 加载（CDN 一次性注入；不阻塞组件渲染）
// ============================================================
const ECHARTS_CDN = 'https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js'

function ensureEcharts() {
  return new Promise((resolve, reject) => {
    if (window.echarts) {
      echartsLib = window.echarts
      resolve(echartsLib)
      return
    }
    if (window.__ECHARTS_LOADING__) {
      const check = setInterval(() => {
        if (window.echarts) {
          clearInterval(check)
          echartsLib = window.echarts
          resolve(echartsLib)
        }
      }, 100)
      setTimeout(() => {
        clearInterval(check)
        if (!window.echarts) reject(new Error('ECharts 加载超时'))
      }, 15000)
      return
    }
    window.__ECHARTS_LOADING__ = true
    const s = document.createElement('script')
    s.src = ECHARTS_CDN
    s.async = true
    s.onload = () => {
      echartsLib = window.echarts
      resolve(echartsLib)
    }
    s.onerror = () => reject(new Error('ECharts CDN 加载失败'))
    document.head.appendChild(s)
  })
}

// ============================================================
// 图表配置
// ============================================================
const baseGrid = { left: 40, right: 24, top: 32, bottom: 32, containLabel: true }

const baseTooltip = {
  trigger: 'axis',
  backgroundColor: 'rgba(20, 28, 48, 0.92)',
  borderColor: 'rgba(0, 212, 255, 0.4)',
  textStyle: { color: '#fff' },
}

function buildManualBarOption(byModule) {
  const sorted = [...byModule].sort((a, b) => a.count - b.count)
  return {
    grid: baseGrid,
    tooltip: {
      ...baseTooltip,
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: (params) => {
        const p = params[0]
        return '<div style="font-weight:600">' + p.name + '</div>用例数：<b>' + p.value + '</b>'
      },
    },
    xAxis: {
      type: 'value',
      axisLine: { lineStyle: { color: 'rgba(255,255,255,0.2)' } },
      axisLabel: { color: 'rgba(255,255,255,0.7)' },
      splitLine: { lineStyle: { color: 'rgba(255,255,255,0.08)' } },
    },
    yAxis: {
      type: 'category',
      data: sorted.map((d) => d.module),
      axisLine: { lineStyle: { color: 'rgba(255,255,255,0.2)' } },
      axisLabel: { color: 'rgba(255,255,255,0.85)' },
    },
    series: [{
      type: 'bar',
      data: sorted.map((d) => d.count),
      itemStyle: {
        color: {
          type: 'linear', x: 0, y: 0, x2: 1, y2: 0,
          colorStops: [
            { offset: 0, color: '#00d4ff' },
            { offset: 1, color: '#a855f7' },
          ],
        },
        borderRadius: [0, 4, 4, 0],
      },
      label: {
        show: true, position: 'right',
        color: 'rgba(255,255,255,0.9)', fontWeight: 600,
      },
      barMaxWidth: 28,
    }],
  }
}

function buildManualPieOption(byPriority) {
  const palette = {
    P0: '#ef4444',
    P1: '#fbbf24',
    P2: '#10b981',
    P3: '#06b6d4',
    未指定: '#94a3b8',
    其他: '#64748b',
  }
  const data = byPriority.map((d) => ({
    name: d.priority,
    value: d.count,
    itemStyle: { color: palette[d.priority] || '#64748b' },
  }))
  return {
    tooltip: {
      ...baseTooltip,
      trigger: 'item',
      formatter: (p) => p.name + '<br/>用例数：<b>' + p.value + '</b>（' + p.percent + '%）',
    },
    legend: {
      orient: 'horizontal',
      bottom: 0,
      textStyle: { color: 'rgba(255,255,255,0.85)' },
    },
    series: [{
      type: 'pie',
      radius: ['45%', '72%'],
      center: ['50%', '45%'],
      avoidLabelOverlap: true,
      label: { color: 'rgba(255,255,255,0.85)', fontWeight: 600 },
      labelLine: { lineStyle: { color: 'rgba(255,255,255,0.4)' } },
      data,
    }],
  }
}

function buildAutoLineOption(lastExecutions) {
  const sorted = [...lastExecutions].sort((a, b) => a.execId.localeCompare(b.execId))
  const xData = sorted.map((d) => d.execTime.slice(5))
  const series = sorted.map((d) => +(d.passRate * 100).toFixed(2))
  return {
    grid: { left: 48, right: 32, top: 24, bottom: 48 },
    tooltip: {
      ...baseTooltip,
      formatter: (params) => {
        const idx = params[0].dataIndex
        const item = sorted[idx]
        return '<div style="font-weight:600">' + item.planName + '</div>'
          + item.execTime + '<br/>'
          + '通过率：<b>' + series[idx] + '%</b><br/>'
          + '用例：' + item.passed + '/' + item.total + ' 通过'
      },
    },
    xAxis: {
      type: 'category',
      data: xData,
      axisLine: { lineStyle: { color: 'rgba(255,255,255,0.2)' } },
      axisLabel: { color: 'rgba(255,255,255,0.75)', rotate: xData.length > 6 ? 30 : 0 },
    },
    yAxis: {
      type: 'value',
      min: 0,
      max: 100,
      axisLabel: { color: 'rgba(255,255,255,0.7)', formatter: '{value}%' },
      splitLine: { lineStyle: { color: 'rgba(255,255,255,0.08)' } },
    },
    series: [{
      type: 'line',
      data: series,
      smooth: true,
      symbol: 'circle',
      symbolSize: 8,
      lineStyle: {
        width: 3,
        color: {
          type: 'linear', x: 0, y: 0, x2: 1, y2: 0,
          colorStops: [
            { offset: 0, color: '#00d4ff' },
            { offset: 1, color: '#10b981' },
          ],
        },
      },
      itemStyle: { color: '#00d4ff', borderColor: '#fff', borderWidth: 2 },
      areaStyle: {
        color: {
          type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [
            { offset: 0, color: 'rgba(0, 212, 255, 0.30)' },
            { offset: 1, color: 'rgba(0, 212, 255, 0.00)' },
          ],
        },
      },
      label: {
        show: true, position: 'top',
        formatter: (p) => p.value + '%',
        color: 'rgba(255,255,255,0.9)', fontWeight: 600,
      },
    }],
  }
}

// ============================================================
// 渲染
// ============================================================
async function renderManualCharts() {
  if (!echartsLib) return
  await nextTick()
  if (manualBarEl.value) {
    if (!manualBarChart) manualBarChart = echartsLib.init(manualBarEl.value)
    manualBarChart.setOption(buildManualBarOption(manual.byModule), true)
  }
  if (manualPieEl.value) {
    if (!manualPieChart) manualPieChart = echartsLib.init(manualPieEl.value)
    manualPieChart.setOption(buildManualPieOption(manual.byPriority), true)
  }
}

async function renderAutoChart() {
  if (!echartsLib) return
  await nextTick()
  if (autoLineEl.value) {
    if (!autoLineChart) autoLineChart = echartsLib.init(autoLineEl.value)
    autoLineChart.setOption(buildAutoLineOption(automation.lastExecutions), true)
  }
}

function resizeAll() {
  manualBarChart?.resize()
  manualPieChart?.resize()
  autoLineChart?.resize()
}

// ============================================================
// 加载数据
// ============================================================
function applyManualData(payload) {
  if (!payload) return
  manual.total = payload.total || 0
  manual.byModule = payload.byModule || []
  manual.byPriority = payload.byPriority || []
  manual.moduleCount = manual.byModule.length
  manual.p0Count = (manual.byPriority.find((d) => d.priority === 'P0') || {}).count || 0
  manual.fileCount = payload.fileCount || 0
}

function applyAutomationData(payload) {
  if (!payload) return
  automation.orchestrationFiles = payload.orchestrationFiles || 0
  automation.plans = payload.plans || 0
  automation.executions = payload.executions || 0
  automation.cases = payload.cases || 0
  automation.passedCases = payload.passedCases || 0
  automation.failedCases = payload.failedCases || 0
  automation.passRate = payload.passRate || 0
  automation.lastExecutions = payload.lastExecutions || []
}

async function reloadAll() {
  if (!projectId.value) return
  loading.manual = true
  loading.automation = true
  try {
    const data = await dashboardApi.getStats(projectId.value)
    if (!data) return
    applyManualData(data.manual)
    applyAutomationData(data.automation)
    try {
      await ensureEcharts()
    } catch (e) {
      console.warn('[dashboard] echarts 加载失败：', e)
    }
    await renderManualCharts()
    await renderAutoChart()
  } finally {
    loading.manual = false
    loading.automation = false
  }
}

// ============================================================
// 生命周期
// ============================================================
onMounted(async () => {
  window.addEventListener('resize', resizeAll)
  // 切换项目时自动刷新数据（持久 watch，组件卸载时自动清理）
  watch(projectId, (v, old) => {
    if (v && v !== old) {
      reloadAll()
    }
  })
  if (projectId.value) {
    await reloadAll()
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeAll)
  manualBarChart?.dispose(); manualBarChart = null
  manualPieChart?.dispose(); manualPieChart = null
  autoLineChart?.dispose(); autoLineChart = null
})
</script>

<style scoped>
.dashboard-page { padding-bottom: 32px; }

.welcome-banner {
  position: relative;
  display: flex; align-items: center; /* 垂直居中：上下等距，高度随内容撑开 */
  background: linear-gradient(135deg, rgba(0, 212, 255, 0.12), rgba(168, 85, 247, 0.08));
  border: 1px solid var(--color-border-glow);
  border-radius: var(--radius);
  padding: 26px 28px;
  margin-bottom: 16px;
  overflow: hidden;
}
.welcome-banner .greet-line {
  display: block; /* 覆盖 .welcome-banner p 的 flex 布局，避免换行文字被裁切 */
  margin: 0;
  font-size: 13px;
  line-height: 1.8;
  color: var(--color-text-2);
}
.welcome-banner .greet-line strong {
  color: var(--color-text);
}

/* 常用功能固定入口 */
.quick-card {
  padding: 16px 20px;
  margin-bottom: 16px;
}
.quick-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 14px;
}
.quick-bar {
  width: 4px;
  height: 16px;
  border-radius: 2px;
  background: linear-gradient(180deg, var(--color-primary), var(--color-secondary));
  box-shadow: 0 0 8px var(--glow-primary);
}
.quick-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text);
}
.quick-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 14px;
}
.quick-item {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  padding: 16px;
  border-radius: var(--radius);
  border: 1px solid var(--color-border);
  background: var(--bg-surface-2);
  cursor: pointer;
  transition: border-color 0.15s, transform 0.15s, box-shadow 0.15s;
}
.quick-item:hover {
  border-color: var(--color-border-glow);
  transform: translateY(-2px);
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.18);
}
.quick-icon-tile {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 10px;
  margin-bottom: 6px;
}
.quick-label {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 100%;
}
.quick-desc {
  font-size: 12px;
  color: var(--color-text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 100%;
}
.welcome-banner::before {
  content: '';
  position: absolute; top: 0; left: 0; bottom: 0; width: 3px;
  background: linear-gradient(180deg, var(--color-primary), var(--color-secondary));
  box-shadow: 0 0 12px var(--glow-primary);
}
.welcome-banner h2 {
  font-size: 18px; font-weight: 600; margin-bottom: 4px;
  display: flex; align-items: center; gap: 8px;
}
.welcome-banner h2::before {
  content: '◆';
  color: var(--color-primary);
  font-size: 12px;
  text-shadow: 0 0 8px var(--glow-primary);
}
.welcome-banner p {
  color: var(--color-text-2);
  font-size: 13px;
  display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
}
.welcome-banner .proj-name { color: var(--color-primary); }
.welcome-banner .path-hint {
  color: var(--color-text-3);
  font-size: 12px;
  opacity: 0.85;
}

.empty-tip {
  display: flex; align-items: center; gap: 16px;
  padding: 28px 32px;
}
.empty-tip .tip-icon { font-size: 36px; color: var(--color-warning); }
.empty-tip .tip-text { flex: 1; }
.empty-tip .tip-title { font-size: 16px; font-weight: 600; margin-bottom: 4px; }
.empty-tip .tip-desc { color: var(--color-text-2); font-size: 13px; }

.block-card {
  margin-top: 16px;
  padding: 20px 24px;
}
.block-header {
  display: flex; justify-content: space-between; align-items: center;
  margin-bottom: 16px;
}
.block-title {
  display: flex; align-items: center; gap: 10px;
  font-size: 16px; font-weight: 600;
}
.block-title .el-icon {
  font-size: 18px; color: var(--color-primary);
  text-shadow: 0 0 8px var(--glow-primary);
}
.block-subtitle {
  color: var(--color-text-3);
  font-size: 12px;
  font-weight: 400;
  margin-left: 8px;
}

.stat-row { margin-bottom: 0 !important; }
.stat-card {
  display: flex; align-items: center; gap: 14px;
  padding: 18px 20px;
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  backdrop-filter: blur(12px);
  transition: var(--transition);
  position: relative; overflow: hidden;
}
.stat-card::before {
  content: ''; position: absolute; top: 0; left: 0; right: 0; height: 1px;
  background: linear-gradient(90deg, transparent, currentColor, transparent);
  opacity: 0.5;
}
.stat-card:hover { transform: translateY(-2px); box-shadow: 0 8px 24px rgba(0,0,0,0.3); }
.stat-card .stat-icon {
  width: 44px; height: 44px; border-radius: var(--radius-sm);
  display: flex; align-items: center; justify-content: center;
  font-size: 22px;
}
.stat-card .stat-icon.success { color: var(--color-accent); background: rgba(16,185,129,0.12); border: 1px solid rgba(16,185,129,0.3); }
.stat-card .stat-icon.warning { color: var(--color-warning); background: rgba(245,158,11,0.12); border: 1px solid rgba(245,158,11,0.3); }
.stat-card .stat-icon.danger  { color: var(--color-danger);  background: rgba(239,68,68,0.12);  border: 1px solid rgba(239,68,68,0.3); }
.stat-card .stat-icon.primary { color: var(--color-primary); background: rgba(0,212,255,0.12); border: 1px solid rgba(0,212,255,0.3); }
.stat-card .stat-icon.info    { color: #a855f7; background: rgba(168,85,247,0.12); border: 1px solid rgba(168,85,247,0.3); }
.stat-card .stat-icon.purple  { color: #c084fc; background: rgba(192,132,252,0.12); border: 1px solid rgba(192,132,252,0.3); }
.stat-text { flex: 1; min-width: 0; }
.stat-card .stat-value { font-size: 22px; font-weight: 700; line-height: 1.2; }
.stat-card .stat-label { font-size: 12px; color: var(--color-text-2); margin-top: 2px; }

.chart-row { margin-top: 16px; }
.chart-card {
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  padding: 16px 18px 12px;
  position: relative;
  min-height: 320px;
}
.chart-card-block { margin-top: 16px; min-height: 360px; }
.chart-title {
  font-size: 14px; font-weight: 600; color: var(--color-text);
  margin-bottom: 8px;
  display: flex; align-items: baseline; gap: 12px;
}
.chart-subtitle {
  color: var(--color-text-3);
  font-size: 12px;
  font-weight: 400;
}
.chart-canvas { width: 100%; height: 300px; }
.chart-canvas-line { width: 100%; height: 340px; }
.chart-empty {
  position: absolute; inset: 0;
  display: flex; align-items: center; justify-content: center;
  color: var(--color-text-3);
  font-size: 13px;
  pointer-events: none;
}
</style>