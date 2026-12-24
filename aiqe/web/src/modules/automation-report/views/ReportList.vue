<!--
  views/ReportList.vue — AI-自动化测试报告
  布局：
    左侧：测试计划列表
    右侧顶部：选中计划的汇总（执行次数、通过率、失败率）
    右侧底部：每次执行的报告列表（执行时间 / 报告ID / 用例总数 / 耗时 / 操作）
-->
<template>
  <div class="page-container">
    <!-- ============================================================
         未选项目
         ============================================================ -->
    <div v-if="!currentProjectId" class="empty-tip">
      <el-empty description="请先到「项目列表」选择一个当前项目">
        <el-button type="primary" @click="goProjectCenter">前往项目列表</el-button>
      </el-empty>
    </div>

    <!-- ============================================================
         主视图：页头 + 左计划列表 + 右汇总+执行列表
         ============================================================ -->
    <template v-else>
      <WorkspaceHeader title="测试报告">
        <template #desc>
          <div class="left-tip">
            <el-icon><InfoFilled /></el-icon>
            <span v-if="currentProject">
              当前项目 <b>{{ currentProject.name }}</b> · 共 {{ plans.length }} 个测试计划
            </span>
            <span v-else>共 {{ plans.length }} 个测试计划</span>
          </div>
        </template>
      </WorkspaceHeader>

      <div class="report-layout">
      <!-- 左：计划列表 -->
      <aside class="plan-side">
        <div class="plan-side-header">
          <div class="plan-side-title">
            <el-icon><FolderOpened /></el-icon>
            <span>测试计划</span>
            <el-tag size="small" effect="plain" type="info">{{ plans.length }}</el-tag>
          </div>
          <el-button :icon="Refresh" size="small" plain :loading="loadingPlans" @click="loadPlans" circle />
        </div>

        <div class="plan-side-tip">
          <el-icon><InfoFilled /></el-icon>
          <span>点击查看该计划的执行报告</span>
        </div>

        <el-empty
          v-if="!loadingPlans && plans.length === 0"
          description="该项目还没有测试计划报告"
          :image-size="80"
        />

        <div v-else class="plan-list" v-loading="loadingPlans">
          <div
            v-for="p in plans"
            :key="p.id"
            class="plan-item"
            :class="{ active: selectedPlanId === p.id }"
            @click="onSelectPlan(p)"
          >
            <div class="plan-item-name" :title="p.name">
              <el-icon class="plan-item-icon"><Calendar /></el-icon>
              <span class="plan-item-text">{{ p.name }}</span>
            </div>
            <div class="plan-item-meta">
              <el-tag size="small" effect="plain" type="success">
                通过 {{ formatRate(p.passRate) }}
              </el-tag>
              <el-tag size="small" effect="plain" :type="failTagType(p.failRate)">
                失败 {{ formatRate(p.failRate) }}
              </el-tag>
              <span class="plan-item-count">{{ p.executionCount }} 次</span>
            </div>
          </div>
        </div>
      </aside>

      <!-- 右：汇总 + 执行列表 -->
      <section class="exec-main">
        <!-- 未选计划 -->
        <el-empty
          v-if="!selectedPlanId"
          :description="missingReport ? '该计划还没有报告，请先完成一次执行' : '请在左侧选择一个测试计划'"
          :image-size="100"
        />

        <template v-else>
          <!-- 顶部汇总 -->
          <div class="summary-row" v-loading="loadingDetail">
            <div class="summary-title">
              <el-icon><DataAnalysis /></el-icon>
              <span class="summary-title-text" :title="selectedPlan?.name">
                {{ selectedPlan?.name || '(已选)' }}
              </span>
              <span class="summary-title-id mono">/{{ selectedPlanId }}</span>
            </div>

            <div class="summary-cards">
              <div class="summary-card summary-card-total">
                <div class="summary-card-label">执行次数</div>
                <div class="summary-card-value">{{ selectedPlan?.executionCount ?? 0 }}</div>
                <div class="summary-card-sub">总执行</div>
              </div>
              <div class="summary-card summary-card-pass">
                <div class="summary-card-label">用例通过率</div>
                <div class="summary-card-value">{{ formatRate(selectedPlan?.passRate) }}</div>
                <div class="summary-card-sub">按用例数加权</div>
              </div>
              <div class="summary-card summary-card-fail">
                <div class="summary-card-label">失败率</div>
                <div class="summary-card-value">{{ formatRate(selectedPlan?.failRate) }}</div>
                <div class="summary-card-sub">含执行中断</div>
              </div>
              <div class="summary-card summary-card-last">
                <div class="summary-card-label">最近一次执行</div>
                <div class="summary-card-value summary-card-value-small">
                  {{ formatExecId(selectedPlan?.lastExecutionAt) }}
                </div>
                <div class="summary-card-sub">按执行时间排序</div>
              </div>
            </div>
          </div>

          <!-- 执行列表 -->
          <div class="exec-list-wrap" v-loading="loadingDetail">
            <div class="exec-list-header">
              <div class="exec-list-title">
                <el-icon><List /></el-icon>
                <span>执行记录</span>
                <el-tag size="small" effect="plain" type="info">{{ executions.length }}</el-tag>
              </div>
              <div class="exec-list-tip mono">
                数据源：<code>AI-自动化测试报告/{{ '{plan}' }}/{{ '{YYYYMMDD-HHMMSS}' }}/</code>
              </div>
            </div>

            <el-empty
              v-if="!loadingDetail && executions.length === 0"
              description="该计划还没有执行记录"
              :image-size="80"
            />

            <el-table
              v-else
              :data="pagedExecutions"
              stripe
              border
              class="exec-table"
            >
              <el-table-column label="执行时间 / 报告 ID" min-width="176" align="left">
                <template #default="{ row }">
                  <div class="exec-time">{{ row.executionAt }}</div>
                  <code class="code-cell">{{ row.id }}</code>
                </template>
              </el-table-column>

              <el-table-column label="用例数" width="82" align="center">
                <template #default="{ row }">
                  <el-tag size="small" effect="plain" type="info">{{ row.caseCount }}</el-tag>
                </template>
              </el-table-column>

              <el-table-column label="耗时 / 结果" min-width="202" align="left">
                <template #default="{ row }">
                  <div class="dur-cell">
                    <span class="dur-text mono">{{ row.durationText }}</span>
                    <span class="dur-counts">
                      <el-tag size="small" type="success" effect="plain">通过 {{ row.passedCount }}</el-tag>
                      <el-tag size="small" type="danger"  effect="plain">失败 {{ row.failedCount }}</el-tag>
                      <el-tag size="small" effect="plain" :type="statusTag(row.status).type">
                        {{ statusTag(row.status).label }}
                      </el-tag>
                    </span>
                  </div>
                </template>
              </el-table-column>

              <el-table-column label="操作" width="243">
                <template #default="{ row }">
                  <div class="row-actions">
                    <el-button size="small" :icon="View" @click="onView(row)">查看</el-button>
                    <el-button size="small" :icon="Download" @click="onDownload(row)">下载</el-button>
                    <el-button size="small" type="danger" :icon="Delete" @click="onDelete(row)">删除</el-button>
                  </div>
                </template>
              </el-table-column>
            </el-table>

            <div class="exec-pagination" v-if="executions.length > 0">
              <el-pagination
                v-model:current-page="page"
                v-model:page-size="pageSize"
                :page-sizes="[10, 20, 50]"
                :total="executions.length"
                layout="total, sizes, prev, pager, next, jumper"
                background
              />
            </div>
          </div>
        </template>
      </section>
      </div>
    </template>

    <!-- ============================================================
         查看报告 - 自封装 HTML 弹窗
         ============================================================ -->
    <el-dialog
      v-model="viewerVisible"
      :title="viewerTitle"
      width="min(880px, 94vw)"
      top="6vh"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <ReportViewer v-if="viewerVisible" :report="viewerReport" />
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Calendar,
  FolderOpened,
  InfoFilled,
  Refresh,
  List,
  DataAnalysis,
  View,
  Delete,
  Download,
} from '@element-plus/icons-vue'

import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import WorkspaceHeader from '../../../components/WorkspaceHeader.vue'
import { automationReportApi } from '../../../api/automation-report.js'
import ReportViewer from '../components/ReportViewer.vue'

const router = useRouter()
const route = useRoute()
const missingReport = ref(false)
let listRequest = 0
let detailRequest = 0
let viewRequest = 0
const projectStore = useCurrentProjectStore()

const currentProjectId = computed(() => projectStore.currentProjectId)
const currentProject = computed(() => projectStore.currentProject)

const plans = ref([])
const loadingPlans = ref(false)

const selectedPlanId = ref('')
const selectedPlan = ref(null)
const executions = ref([])
const loadingDetail = ref(false)

// 执行列表分页（后端一次返回全量，前端切片展示）
const page = ref(1)
const pageSize = ref(10)
const pagedExecutions = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return executions.value.slice(start, start + pageSize.value)
})

const viewerVisible = ref(false)
const viewerReport = ref(null)
const viewerTitle = ref('测试报告')

// ---------- 计划列表 ----------
async function loadPlans() {
  const request = ++listRequest
  if (!currentProjectId.value) {
    loadingPlans.value = false
    plans.value = []
    return
  }
  loadingPlans.value = true
  try {
    const resp = await automationReportApi.listPlans(currentProjectId.value)
    if (request !== listRequest) return
    if (resp.ok) {
      plans.value = Array.isArray(resp.data) ? resp.data : []
      const requested = route.query.project === currentProjectId.value ? route.query.plan : ''
      const target = selectedPlanId.value || requested
      const match = plans.value.find(p => p.id === target)
      missingReport.value = !!requested && !match
      if (missingReport.value) {
        selectedPlanId.value = ''
        selectedPlan.value = null
        executions.value = []
      } else {
        const latest = [...plans.value].sort((a, b) =>
          (b.lastExecutionAt || '').localeCompare(a.lastExecutionAt || ''))[0]
        if (match || latest) await onSelectPlan(match || latest)
        else {
          selectedPlanId.value = ''
          selectedPlan.value = null
          executions.value = []
        }
      }
    } else {
      ElMessage.error(resp.message || '加载测试计划失败')
    }
  } catch (e) {
    ElMessage.error('加载测试计划失败：' + (e?.message || e))
  } finally {
    if (request === listRequest) loadingPlans.value = false
  }
}

// ---------- 计划详情 + 执行列表 ----------
async function onSelectPlan(p) {
  missingReport.value = false
  selectedPlan.value = null
  executions.value = []
  selectedPlanId.value = p.id
  page.value = 1
  await loadPlanDetail()
}

async function loadPlanDetail() {
  if (!currentProjectId.value || !selectedPlanId.value) return
  const request = ++detailRequest
  loadingDetail.value = true
  try {
    const resp = await automationReportApi.getPlan(currentProjectId.value, selectedPlanId.value)
    if (request !== detailRequest) return
    if (resp.ok) {
      selectedPlan.value = resp.data?.plan || null
      executions.value = Array.isArray(resp.data?.executions) ? resp.data.executions : []
    } else {
      ElMessage.error(resp.message || '加载执行记录失败')
    }
  } catch (e) {
    ElMessage.error('加载执行记录失败：' + (e?.message || e))
  } finally {
    if (request === detailRequest) loadingDetail.value = false
  }
}

// ---------- 查看 ----------
async function onView(row) {
  const request = ++viewRequest
  viewerTitle.value = `${row.planName || ''} · ${row.executionAt}`
  viewerReport.value = null
  viewerVisible.value = true
  try {
    const resp = await automationReportApi.getCustomReport(
      currentProjectId.value,
      selectedPlanId.value,
      row.id,
    )
    if (request !== viewRequest) return
    if (resp.ok) {
      viewerReport.value = resp.data
    } else {
      ElMessage.error(resp.message || '加载报告失败')
      viewerVisible.value = false
    }
  } catch (e) {
    if (request !== viewRequest) return
    ElMessage.error('加载报告失败：' + (e?.message || e))
    viewerVisible.value = false
  }
}

// ---------- 删除 ----------
async function onDelete(row) {
  try {
    await ElMessageBox.confirm(
      `确认删除执行记录「${row.id}」？该目录将被永久删除。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    const resp = await automationReportApi.removeExecution(
      currentProjectId.value,
      selectedPlanId.value,
      row.id,
    )
    if (resp.ok) {
      ElMessage.success('已删除')
      // 重新拉详情（删除后当前页可能越界，收敛到有效页码）
      const previousPage = page.value
      await loadPlans()
      const maxPage = Math.max(1, Math.ceil(executions.value.length / pageSize.value))
      page.value = Math.min(maxPage, previousPage)
    } else {
      ElMessage.error(resp.message || '删除失败')
    }
  } catch (e) {
    ElMessage.error('删除失败：' + (e?.message || e))
  }
}

// ---------- 下载 ----------
async function onDownload(row) {
  try {
    const resp = await automationReportApi.downloadExecution(
      currentProjectId.value,
      selectedPlanId.value,
      row.id,
    )
    if (!resp.ok) {
      ElMessage.error('下载失败')
      return
    }
    const { blob, filename } = resp.data
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.style.display = 'none'
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
    ElMessage.success('已开始下载')
  } catch (e) {
    ElMessage.error('下载失败：' + (e?.message || e))
  }
}

function goProjectCenter() {
  router.push('/project-center')
}

// ---------- 工具 ----------
function formatRate(r) {
  if (r === null || r === undefined) return '0.0%'
  return `${(Number(r) * 100).toFixed(1)}%`
}

function formatExecId(s) {
  if (!s) return '—'
  // YYYYMMDD-HHMMSS → YYYY-MM-DD HH:MM:SS
  if (s.length === 15 && s[8] === '-') {
    return `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)} ${s.slice(9, 11)}:${s.slice(11, 13)}:${s.slice(13, 15)}`
  }
  return s
}

function failTagType(r) {
  if (!r || r <= 0) return 'info'
  if (r >= 0.5) return 'danger'
  if (r >= 0.1) return 'warning'
  return 'info'
}

function statusTag(s) {
  switch (s) {
    case 'passed': return { type: 'success', label: '全部通过' }
    case 'broken': return { type: 'danger',  label: '执行中断' }
    case 'mixed':  return { type: 'warning', label: '部分通过' }
    default:       return { type: 'info',    label: '未知' }
  }
}

// ---------- 生命周期 ----------
onMounted(async () => {
  await loadPlans()
})

// 切换项目时：重新加载
watch(currentProjectId, async () => {
  detailRequest++
  viewRequest++
  missingReport.value = false
  viewerVisible.value = false
  viewerReport.value = null
  loadingDetail.value = false
  plans.value = []
  selectedPlanId.value = ''
  selectedPlan.value = null
  executions.value = []
  page.value = 1
  await loadPlans()
})
</script>

<style scoped>
/* 操作列：与 MCP 中心一致（左对齐小号按钮组） */
.row-actions {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
}

.page-container {
  /* 占满布局分配的高度，内容超出时内部滚动 */
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.empty-tip {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}

/* 页头说明里的提示行 */
.left-tip {
  color: var(--color-text-3);
  font-size: 13px;
  display: flex; align-items: center; gap: 6px;
}
.left-tip b { color: var(--color-text); font-weight: 600; }

.page-container { container-type: inline-size; }
.exec-time { font-size: 13px; white-space: nowrap; }
.report-layout {
  display: grid;
  grid-template-columns: clamp(235px, 22%, 320px) minmax(0,1fr);
  gap: 16px;
  flex: 1;
  min-height: 0;
}

/* ===== 左：计划列表 ===== */
.plan-side {
  display: flex;
  flex-direction: column;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: var(--bg-surface);
  overflow: hidden;
  min-height: 0;
}
.plan-side-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--color-border);
}
.plan-side-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  font-size: 14px;
  flex: 1;
  color: var(--color-text);
}
.plan-side-tip {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 10px 16px;
  font-size: 12px;
  color: var(--color-text-3);
  background: rgba(0, 212, 255, 0.06);
  border-bottom: 1px solid var(--color-border);
}
.plan-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.plan-item {
  padding: 10px 12px;
  border-radius: 6px;
  border: 1px solid var(--color-border);
  background: var(--bg-surface-2);
  cursor: pointer;
  transition: all 0.15s;
}
.plan-item:hover {
  background: var(--bg-hover);
  border-color: var(--color-border-glow);
}
.plan-item.active {
  background: rgba(0, 212, 255, 0.12);
  border-color: var(--color-primary);
  box-shadow: 0 0 0 2px rgba(0, 212, 255, 0.15);
}
.plan-item-name {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text);
}
.plan-item-icon { color: var(--color-primary); flex-shrink: 0; }
.plan-item-text {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.plan-item-meta {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 6px;
  flex-wrap: wrap;
}
.plan-item-count {
  font-size: 11px;
  color: var(--color-text-4);
  margin-left: auto;
}

/* ===== 右：汇总 + 执行列表 ===== */
.exec-main {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
  min-width: 0;
}

.summary-row {
  padding: 16px 20px;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: var(--bg-surface);
}
.summary-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 12px;
  color: var(--color-text);
}
.summary-title-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 70%;
}
.summary-title-id {
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 45%;
  font-size: 12px;
  color: var(--color-text-3);
  background: rgba(148, 163, 184, 0.15);
  padding: 1px 8px;
  border-radius: 4px;
}
.summary-cards {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}
.summary-card {
  padding: 12px 14px;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: var(--bg-surface-2);
}
.summary-card-label { font-size: 12px; color: var(--color-text-3); }
.summary-card-value {
  font-size: 22px;
  font-weight: 700;
  margin-top: 4px;
  color: var(--color-text);
}
.summary-card-value-small { font-size: 14px; font-weight: 600; }
.summary-card-sub { font-size: 11px; color: var(--color-text-4); margin-top: 4px; }
.summary-card-pass .summary-card-value { color: var(--color-accent); }
.summary-card-fail .summary-card-value { color: var(--color-danger); }
.summary-card-total .summary-card-value { color: var(--color-primary); }
.summary-card-last .summary-card-value { color: var(--color-text-2); font-family: var(--font-mono); }

.exec-list-wrap {
  flex: 1;
  display: flex;
  flex-direction: column;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: var(--bg-surface);
  overflow: hidden;
  min-height: 0;
}
.exec-list-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--color-border);
}
.exec-list-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  font-size: 14px;
  color: var(--color-text);
}
.exec-list-tip {
  margin-left: auto;
  font-size: 11px;
  color: var(--color-text-4);
}
.exec-list-tip code {
  background: rgba(148, 163, 184, 0.15);
  padding: 1px 6px;
  border-radius: 4px;
}
.exec-table {
  flex: 1;
}

.exec-pagination {
  display: flex;
  justify-content: flex-end;
  padding: 10px 16px;
  border-top: 1px solid var(--color-border);
  background: var(--bg-surface);
}

.code-cell {
  background: rgba(148, 163, 184, 0.15);
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 12px;
  font-family: var(--font-mono);
}

.dur-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
  align-items: flex-start;
}
.dur-text {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text);
}
.dur-counts {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  flex-wrap: wrap;
}

.action-buttons {
  display: flex;
  gap: 4px;
  justify-content: center;
}
.action-buttons .del-btn,
.action-buttons .del-btn:hover,
.action-buttons .del-btn:focus {
  color: var(--color-danger);
}
@container (max-width: 990px) {
  .report-layout { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(420px, 1fr); }
  .plan-side .plan-side-tip, .exec-list-tip { display: none; }
  .plan-side .plan-list { display: flex; overflow-x: auto; padding: 6px; gap: 8px; }
  .plan-list .plan-item { flex: none; width: 240px; margin: 0; }
  .summary-card-sub { display: none; }
  .summary-cards { gap: 6px; }
  .summary-card { padding: 8px; }
  .exec-pagination { overflow: auto; justify-content: start; }
}
@container (max-width: 560px) {
  .summary-cards { grid-template-columns: repeat(2, 1fr); }
  .report-layout { grid-template-rows: auto minmax(560px, 1fr); }
}
</style>
