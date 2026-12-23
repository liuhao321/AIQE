<template>
  <main class="desk">
    <header class="heading">
      <h1>仪表盘</h1>
      <button v-if="project.isSet" class="link" @click="go('/environment')">项目环境与变量</button>
      <button v-if="project.isSet" class="link" @click="go('/workspace')"><el-icon><FolderOpened /></el-icon>工作空间</button>
      <el-button v-if="project.isSet" :icon="Refresh" :loading="busy" @click="reload">刷新</el-button>
    </header>

    <section v-if="!project.isSet" class="panel empty">
      <template v-if="project.loadError">
        <p role="alert">项目加载失败，{{ project.loadError }}</p>
        <el-button type="primary" :icon="Refresh" @click="project.restore">重试</el-button>
      </template>
      <el-skeleton v-else :rows="4" animated aria-label="正在加载项目" />
    </section>

    <template v-else>
      <section v-if="missing.length || scanError" class="setup panel">
        <div>
          <h2>{{ scanError ? '项目目录状态读取失败' : exists ? '补齐项目目录' : '初始化项目目录' }}</h2>
          <p>{{ project.currentProject.workspaceLabel || project.currentName }}</p>
          <small v-if="scanError">{{ scanError }}</small>
          <small v-if="missing.length && !scanError">将新建 {{ missing.length }} 个目录，保留已有文件。</small>
          <details v-if="missing.length && !scanError"><summary>查看目录</summary>{{ missing.join('、') }}</details>
        </div>
        <el-button v-if="scanError" @click="scan">重新检查</el-button>
        <el-button v-else-if="project.canManage" type="primary" @click="initializing=true">{{ exists ? '补齐目录' : '初始化项目目录' }}</el-button>
        <small v-else>请联系项目管理员补齐目录</small>
      </section>
      <TemplateSetup v-if="initializing" @close="initializing=false" @created="reload"/>
      <StudioSummary :key="project.currentProjectId" :pid="project.currentProjectId" :loading="busy"/>
      <nav class="steps panel" aria-label="测试流程">
        <button v-for="(step, i) in steps" :key="step.title" @click="step.open">
          <el-icon><component :is="step.icon" /></el-icon>
          <span><strong>{{ step.title }}</strong><small>{{ step.desc }}</small></span>
          <el-icon v-if="i < steps.length - 1" class="arrow"><ArrowRight /></el-icon>
        </button>
      </nav>

      <section v-if="failed" class="panel empty" role="alert">
        项目统计加载失败
        <el-button :loading="busy" @click="reload">重新加载</el-button>
      </section>
      <el-skeleton v-else-if="!stats" :rows="5" animated />
      <template v-else>
        <section class="panel runs">
          <header>
            <h2>最近计划执行</h2>
            <button v-if="runs.length" class="filter" :aria-pressed="onlyFailed" @click="onlyFailed = !onlyFailed">
              只看失败（{{ failures.length }}）
            </button>
            <button class="link" @click="go('/workspace/automation-report')">计划报告 <el-icon><ArrowRight /></el-icon></button>
          </header>
          <div v-if="!runs.length" class="empty">
            <p>{{ nextStep.hint }}</p>
            <el-button type="primary" @click="nextStep.open">{{ nextStep.title }}</el-button>
          </div>
          <div v-else-if="onlyFailed && !failures.length" class="empty">最近 {{ runs.length }} 次执行中没有失败记录</div>
          <div v-else class="run-list">
            <button v-for="r in (onlyFailed ? failures : runs)" :key="r.planId + '/' + r.execId" class="run" @click="view(r)">
              <span class="status" :class="{ warn: r.failed, ok: r.total && r.passed === r.total }">
                {{ r.failed ? r.failed + ' 条失败' : !r.total ? '暂无结果' : r.passed === r.total ? '全部通过' : '未全通过' }}
              </span>
              <strong :title="r.planName + ' · ' + r.planId"><small v-if="r.historicalPlan" class="history-label">历史计划</small>{{ r.planName }}</strong>
              <time>{{ r.execTime }}</time>
              <span class="result">{{ r.passed }} / {{ r.total }} 通过</span>
              <span class="rate">{{ percent(r) }}</span>
              <span class="link">查看报告 <el-icon><ArrowRight /></el-icon></span>
            </button>
          </div>
        </section>

        <div class="summary">
          <section class="panel">
            <header><h2>自动化计划</h2><span>累计执行 {{ auto.executions }} 次</span></header>
            <div class="metrics">
              <div><b>{{ auto.cases }}</b>执行用例</div>
              <div title="包含执行中断的用例"><b>{{ auto.failedCases ?? 0 }}</b>失败用例</div>
              <div><b>{{ auto.cases ? rate(auto.passRate) : '—' }}</b>整体通过率</div>
            </div>
            <h3>通过率趋势 <small v-if="runs.length">最近 {{ runs.length }} 次 · 从早到晚</small></h3>
            <div v-if="runs.length" class="trend">
              <button v-for="r in [...runs].reverse()" :key="r.planId + '/' + r.execId"
                :title="r.planName + ' · ' + r.execTime" @click="view(r)">
                {{ percent(r) }}
                <span><i :style="{ height: r.total ? rate(r.passRate) : '0%' }"></i></span>
              </button>
            </div>
            <p v-else class="note">首次执行后显示通过率变化。</p>
          </section>
          <section class="panel">
            <header><h2>手工测试</h2><span>{{ manual.fileCount }} 个用例文件</span></header>
            <div class="metrics">
              <div><b>{{ manual.total }}</b>测试用例</div>
              <div><b>{{ manual.byPriority.find(d => d.priority === 'P0')?.count ?? 0 }}</b>P0 用例</div>
              <div><b>{{ manual.byModule.length }}</b>覆盖模块</div>
            </div>
            <h3>用例分布
              <button v-for="label in ['按模块', '按优先级']" :key="label" class="filter"
                :aria-pressed="group === label" @click="group = label">{{ label }}</button>
            </h3>
            <div class="distribution">
              <div v-for="item in groups" :key="item.module || item.priority">
                <span :title="item.module">{{ item.module || item.priority }}</span>
                <span class="track"><i :style="{ width: rate(item.count / (manual.total || 1)) }"></i></span>
                {{ item.count }}
              </div>
              <p v-if="!groups.length" class="note">尚未统计到手工用例。</p>
            </div>
          </section>
        </div>
      </template>
    </template>
    <el-dialog v-model="visible" title="执行报告" width="min(900px, 94vw)" top="5vh" destroy-on-close append-to-body>
      <ReportViewer v-if="report" :report="report" />
      <el-skeleton v-else :rows="5" animated />
    </el-dialog>
  </main>
</template>

<script setup>
import StudioSummary from '../../studio/Summary.vue'
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowRight, FolderOpened, Refresh } from '@element-plus/icons-vue'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { projectTeam } from '../../project/team.js'
import TemplateSetup from '../../project/TemplateSetup.vue'
import { dashboardApi } from '../../../api/dashboard.js'
import { automationReportApi } from '../../../api/automation-report.js'
import ReportViewer from '../../automation-report/components/ReportViewer.vue'

const project = useCurrentProjectStore()
const missing = ref([])
const exists = ref(false)
const initializing = ref(false)
const scanError = ref('')
async function scan() {
  const id = project.currentProjectId
  if (!id) return
  try {
    const rows = await projectTeam(id).preview()
    if (id !== project.currentProjectId) return
    scanError.value = ''
    exists.value = rows.some(r => r.exists && !['AI-知识库','AI-环境变量'].includes(r.path))
    missing.value = rows.filter(r => !r.exists).map(r=>r.path)
  } catch (err) {
    if (id === project.currentProjectId) scanError.value = err.message || '请检查工作空间服务并重试'
  }
}
const router = useRouter()
const go = path => router.push(path)
const stats = ref(null)
const manual = computed(() => stats.value?.manual)
const auto = computed(() => stats.value?.automation)
const runs = computed(() => auto.value?.lastExecutions || [])
const failures = computed(() => runs.value.filter(r => r.failed > 0))
const onlyFailed = ref(false)
const group = ref('按模块')
const groups = computed(() => group.value === '按模块' ? manual.value.byModule : manual.value.byPriority)
const rate = n => Number((100 * n).toFixed(1)) + '%'
const percent = r => r.total ? rate(r.passRate) : '—'

const steps = computed(() => [
  { title: '需求管理', desc: '验收标准与 AI 测试设计', icon: 'Tickets', open: () => go('/requirements') },
  { title: '用例管理', desc: manual.value ? manual.value.total + ' 条手工用例' : '查看用例文件',
    icon: 'DocumentChecked', open: () => go('/cases') },
  { title: '流程编排', desc: auto.value ? auto.value.orchestrationFiles + ' 个编排' : '组织测试步骤',
    icon: 'Connection', open: () => go('/workspace/automation-flow-linear') },
  { title: '测试计划', desc: auto.value ? auto.value.plans + ' 个计划' : '选择环境并执行',
    icon: 'Calendar', open: () => go('/workspace/automation-plan') },
  { title: '测试报告', desc: auto.value ? auto.value.executions + ' 次执行' : '查看历史结果',
    icon: 'DataAnalysis', open: () => go('/workspace/automation-report') },
])

const nextStep = computed(() => {
  if (auto.value.plans) return { ...steps.value[3], hint: '还没有执行报告。打开计划，确认环境后启动测试。' }
  if (auto.value.orchestrationFiles) return { ...steps.value[3], hint: '已有编排，接下来可以选择流程并创建测试计划。' }
  if (manual.value.total) return { ...steps.value[1], hint: '先打开手工用例，同步到自动化用例后再编排流程。' }
  return { ...steps.value[0], hint: '从一条需求开始，让 AI 帮你梳理测试点和用例。' }
})

const busy = ref(false)
const failed = ref(false)
const report = ref(null)
const visible = ref(false)
let request = 0
let reportRequest = 0

async function reload() {
  scan()
  const id = ++request
  busy.value = true
  failed.value = false
  try {
    const data = await dashboardApi.getStats(project.currentProjectId)
    if (id === request) {
      stats.value = data
      failed.value = !data
    }
  } catch {
    if (id === request) failed.value = true
  } finally {
    if (id === request) busy.value = false
  }
}

async function view(row) {
  const id = ++reportRequest
  report.value = null
  visible.value = true
  try {
    const res = await automationReportApi.getCustomReport(project.currentProjectId, row.planId, row.execId)
    if (id !== reportRequest || !visible.value) return
    if (!res.ok || !res.data) throw new Error(res.message || '报告不存在')
    report.value = res.data
  } catch (err) {
    if (id !== reportRequest || !visible.value) return
    visible.value = false
    ElMessage.error(err.message || '报告加载失败')
  }
}

watch(() => project.currentProject?.id, id => {
  request++
  reportRequest++
  visible.value = false
  stats.value = report.value = null
  onlyFailed.value = false
  if (id) reload()
}, { immediate: true })
</script>

<style scoped>
.desk {
  container-type: inline-size;
  padding: 20px clamp(14px, 2vw, 32px) 30px;
  gap: 18px; overflow: auto; font-variant-numeric: tabular-nums;
}
.desk > * { flex: none; }
.panel {
  min-width: 0; border-radius: var(--radius-lg);
  background: var(--bg-surface-2); border: 1px solid var(--color-border);
}
header, .link, h3, .steps button, .status { display: flex; align-items: center; gap: 8px; }
header { padding: 16px 20px; font-size: 13px; color: var(--color-text-3); }
.heading h1 { margin: 0 auto 0 0; }
.heading { padding: 0; gap: 16px; flex-wrap: wrap; }
.setup { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; padding: 16px 20px; gap: 12px; border-left: 3px solid var(--color-primary); }
.setup div { flex: 1; min-width: min(240px, 100%); overflow-wrap: anywhere; }
.setup p, .setup small { color: var(--color-text-2); font-size: 13px; line-height: 1.8; }
.setup details { font-size: 13px; line-height: 1.8; color: var(--color-text-2); }
.setup summary { color: var(--color-primary); cursor: pointer; }
h1, h2, strong, b { font-weight: 600; color: var(--color-text); }
h1, h2 { margin-right: auto; }
h1, .run strong, .distribution div > span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
h1 { font-size: 22px; }
h2 { font-size: 16px; }
.link { font-size: 13px; color: var(--color-primary); gap: 5px; white-space: nowrap; }
.link:hover { text-decoration: underline; }
.steps { display: grid; grid-template-columns: repeat(5, 1fr); padding: 8px; }
.steps button { text-align: left; padding: 15px 10px; border-radius: var(--radius); gap: 12px; }
.steps button > i:first-child {
  color: var(--color-primary); font-size: 20px; background: color-mix(in srgb, var(--color-primary) 10%, transparent);
  height: 38px; width: 38px; border-radius: 10px;
}
.steps strong { font-size: 14px; }
small { display: block; font-size: 12px; color: var(--color-text-3); font-weight: 400; }
.steps small { margin-top: 5px; }
.arrow { margin-left: auto; color: var(--color-text-4); }
.filter { font-size: 12px; padding: 5px 8px; color: var(--color-text-2); border: 1px solid var(--color-border); border-radius: 6px; }
.filter[aria-pressed=true] { color: var(--color-primary); border-color: var(--color-border-glow); background: var(--bg-hover); }
.runs header { gap: 18px; }
.run-list { max-height: 264px; overflow: auto; }
.history-label { color: var(--color-text-2); font-weight: 400; margin-right: 8px; }
.run {
  width: 100%; text-align: left; display: grid; align-items: center; gap: 16px; padding: 0 20px;
  grid-template-columns: 90px minmax(0,1fr) 150px 116px 65px 85px;
  height: 52px; font-size: 13px; color: var(--color-text-2); border-top: 1px solid var(--color-border);
}
.steps button:hover, .run:hover, .filter:hover, .trend button:hover { background: var(--bg-hover); }
.status { font-size: 12px; color: var(--color-warning); }
.status::before { content: ''; border-radius: 50%; width: 7px; height: 7px; background: var(--mark, var(--color-warning)); }
.warn { --mark: var(--color-danger); color: var(--color-danger); }
.ok { --mark: var(--color-accent); color: var(--color-accent); }
time { font-size: 12px; color: var(--color-text-3); }
.run .link { justify-self: end; }
.rate { font-weight: 600; }
.empty { display: grid; justify-items: center; padding: 32px 20px; gap: 18px; color: var(--color-text-2); }
.summary { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 18px; }
.metrics { display: grid; grid-template-columns: repeat(3,1fr); padding: 0 20px 16px; border-bottom: 1px solid var(--color-border); }
.metrics div, .note { color: var(--color-text-3); font-size: 13px; }
b { font-size: 23px; display: block; margin-bottom: 3px; }
h3 { padding: 12px 20px; font-size: 14px; min-height: 52px; }
h3 > :first-child { margin-left: auto; }
.distribution, .trend { margin: 0 20px 16px; overflow: auto; }
.distribution { max-height: 112px; }
.distribution div { display: grid; grid-template-columns: 28% 1fr 42px; gap: 12px; align-items: center; height: 27px; font-size: 13px; }
.track, .trend span { display: block; background: var(--bg-hover); border-radius: 5px; overflow: hidden; }
.track { height: 7px; }
.track i, .trend i { display: block; background: var(--color-primary-2); height: 100%; border-radius: inherit; }
.trend { display: flex; gap: 4px; }
.trend button { flex: 1; min-width: 39px; font-size: 11px; color: var(--color-text-2); }
.trend span { display: flex; align-items: end; height: 82px; margin: 6px auto 0; width: min(64%, 38px); }
.trend i { width: 100%; background: linear-gradient(var(--color-accent),var(--color-primary-3)); }
.trend + p, h3 + .note { margin: 0 20px 18px; }
@container (max-width: 990px) {
  .steps button { flex-direction: column; gap: 6px; text-align: center; padding: 8px 2px; }
  .arrow { display: none; }
  .run { grid-template-columns: 78px minmax(0,1fr) 145px 100px 52px 74px; gap: 8px; }
}
@container (max-width: 780px) {
  .summary { grid-template-columns: 1fr; }
  .run { grid-template-columns: 72px minmax(0,1fr) 50px 74px; padding: 0 12px; }
  .result, time, .steps small { display: none; }
}
@container (max-width: 520px) {
  .steps { grid-template-columns: repeat(3,1fr); }
  .steps strong { font-size: 12px; }
  .run { grid-template-columns: 68px minmax(0,1fr) 72px; }
  .rate { display: none; }
  header, .runs header { padding: 12px; flex-wrap: wrap; gap: 6px; }
  .heading h1 { width: 100%; }
  h2 { font-size: 14px; }
}
</style>
