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
         列表模式
         ============================================================ -->
    <template v-else-if="viewMode === 'list'">
      <!-- 操作栏：标题 + 数量 + 「!」悬停提示（左） / 按钮组（右），底部细分割线 -->
      <div class="page-action-bar">
        <div class="page-title-area">
          <h1 class="page-title">
            文件计划
            <span class="count">共 {{ plans.length }} 个计划</span>
            <el-tooltip placement="bottom" effect="dark" popper-class="action-hint-popper">
              <template #content>
                <span v-if="currentProject">
                  当前项目 {{ currentProject.name }}，文件落盘到 <code v-pre>AI-自动化测试计划/plan-{YYYYMMDD-HHMMSS}-{名称}/meta.yaml</code>
                </span>
                <span v-else>共 {{ plans.length }} 个计划</span>
              </template>
              <el-icon class="hint-icon"><InfoFilled /></el-icon>
            </el-tooltip>
          </h1>
        </div>
        <div class="right-actions">
          <el-button @click="router.push({ name: 'AutomationFlowLinear' })">流程编排</el-button>
          <el-button :icon="Refresh" :loading="loading" @click="refreshList" :disabled="!currentProjectId">刷新</el-button>
          <el-button type="primary" :icon="Plus" @click="openCreateDialog" :disabled="!currentProjectId">新增计划</el-button>
        </div>
      </div>

      <el-empty
        v-if="!loading && plans.length === 0"
        description="该项目还没有测试计划，点击右上角「新增计划」创建"
      />

      <!-- 卡片网格：布局与 Skill 中心一致 -->
      <div v-else v-loading="loading" class="plan-body">
        <div class="plan-grid">
          <article
            v-for="p in plans"
            :key="p.id"
            class="plan-card"
            :class="{ 'is-running': isPlanLiveRunning(p.id) }"
          >
            <el-tag v-if="p.id === route.query.planId" size="small">从用例生成</el-tag>
            <div class="card-head">
              <div class="card-icon">
                <el-icon><Calendar /></el-icon>
              </div>
              <h3 class="card-title" :title="p.name">{{ p.name || '(未命名)' }}</h3>
              <el-tag size="small" :type="priorityTag(p.priority).type" effect="plain">
                {{ priorityTag(p.priority).label }}
              </el-tag>
              <el-button v-if="liveRuns.has(p.id)" size="small" type="warning" plain class="live-tag"
                @click="openLiveLog(p.id)">
                <el-icon class="live-icon"><Loading /></el-icon>
                {{ liveRuns.get(p.id).status === 'queued' ? '排队中' : '执行中' }} · 查看日志
              </el-button>
            </div>

            <p class="card-desc">{{ p.description || '（无说明）' }}</p>

            <div class="card-footer">
              <div class="meta-info">
                <div class="meta-row">
                  <el-icon class="meta-icon"><Connection /></el-icon>
                  <span>编排 <b>{{ p.flowCount }}</b></span>
                </div>
                <div class="meta-row">
                  <el-icon class="meta-icon"><Cpu /></el-icon>
                  <span>{{ p.environmentKey ? `环境：${envLabel(p.environmentKey)}` : '未设执行环境' }}</span>
                </div>
                <div class="meta-row">
                  <el-icon class="meta-icon"><Clock /></el-icon>
                  <span>{{ formatTime(p.updatedAt) }}</span>
                </div>
              </div>
              <div class="actions">
                <button class="action-btn labeled" title="编辑计划" aria-label="编辑计划" @click="onEdit(p)">
                  <el-icon><Edit /></el-icon>编辑
                </button>
                <button
                  class="action-btn labeled run"
                  :title="startingPlanId === p.id ? '启动中…' : '立即执行'"
                  :aria-label="'立即执行'"
                  :disabled="isPlanLiveRunning(p.id) || startingPlanId === p.id"
                  @click="openRunConfirm(p)"
                >
                  <el-icon :class="{ 'spin-icon': startingPlanId === p.id }">
                    <Loading v-if="startingPlanId === p.id" /><VideoPlay v-else />
                  </el-icon>执行
                </button>
                <button class="action-btn labeled" title="执行记录" aria-label="执行记录" @click="openRunListOf(p)">
                  <el-icon><Memo /></el-icon>记录
                </button>
                <button class="action-btn labeled" title="查看测试报告"
                  @click="router.push({ name: 'AutomationReport', query: { plan: p.id, project: currentProjectId } })">
                  <el-icon><Document /></el-icon>报告
                </button>
                <button class="action-btn" title="复制" aria-label="复制" @click="onDuplicate(p)">
                  <el-icon><CopyDocument /></el-icon>
                </button>
                <button class="action-btn danger" title="删除" aria-label="删除" @click="onDelete(p)">
                  <el-icon><Delete /></el-icon>
                </button>
              </div>
            </div>
          </article>
        </div>
      </div>

      <!-- 新增弹窗（仅 name + description；提交后切到编辑视图） -->
      <el-dialog
        v-model="createVisible"
        title="新增测试计划"
        width="520px"
        :close-on-click-modal="false"
      >
        <el-form
          ref="createFormRef"
          :model="createForm"
          :rules="createRules"
          label-position="top"
        >
          <el-form-item label="计划名称" prop="name" required>
            <el-input
              v-model="createForm.name"
              placeholder="例如：登录成功 → 发布反馈"
              maxlength="200"
              show-word-limit
              clearable
            />
          </el-form-item>
          <el-form-item label="说明" prop="description">
            <el-input
              v-model="createForm.description"
              type="textarea"
              :rows="3"
              placeholder="可选，简要描述该计划的用途"
              maxlength="1000"
              show-word-limit
            />
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="createVisible = false">取消</el-button>
          <el-button type="primary" :loading="creating" @click="onCreateSubmit">创建并编辑</el-button>
        </template>
      </el-dialog>
    </template>

    <!-- ============================================================
         编辑模式
         ============================================================ -->
    <template v-else-if="viewMode === 'edit' && editing">
      <div class="edit-page" v-loading="editLoading">
        <!-- 基本信息（可折叠，默认收起；收起时标题后显示计划名称） -->
        <div class="edit-card">
          <div class="edit-card-header clickable" @click="basicCollapsed = !basicCollapsed">
            <el-icon><Document /></el-icon>
            <span>基本信息</span>
            <span
              v-if="basicCollapsed && editForm.name"
              class="basic-brief"
              :title="editForm.name"
            >{{ editForm.name }}</span>
            <span class="grow" />
            <el-button size="small" :icon="ArrowLeft" @click.stop="onEditCancel">返回列表</el-button>
            <el-button
              size="small"
              :icon="Memo"
              @click.stop="openRunListOf(editing)"
            >执行记录</el-button>
            <el-button
              size="small"
              type="warning"
              plain
              :icon="VideoPlay"
              :disabled="!selectedFlows.length || isPlanLiveRunning(editing.id)"
              :loading="startingPlanId === editing.id"
              @click.stop="openRunConfirm(editing)"
            >立即执行</el-button>
            <el-button size="small" type="primary" :icon="Check" :loading="saving" @click.stop="onSave">保存</el-button>
            <el-icon class="fold-arrow" :class="{ collapsed: basicCollapsed }"><ArrowDown /></el-icon>
          </div>
          <el-form
            v-show="!basicCollapsed"
            :model="editForm"
            :rules="editRules"
            label-position="top"
            class="edit-form compact"
          >
            <div class="basic-row">
              <el-form-item label="计划名称" prop="name" required class="fi-name">
                <el-input
                  v-model="editForm.name"
                  placeholder="请输入计划名称"
                  maxlength="200"
                  show-word-limit
                  clearable
                />
              </el-form-item>
              <el-form-item label="ID" class="fi-id">
                <code class="id-mono" :title="editing.id">{{ editing.id }}</code>
              </el-form-item>
            </div>
            <el-form-item label="说明" prop="description">
              <el-input
                v-model="editForm.description"
                type="textarea"
                :rows="2"
                placeholder="可选，简要描述该计划的用途"
                maxlength="1000"
                show-word-limit
              />
            </el-form-item>
          </el-form>
        </div>

        <!-- 执行设置：环境 + 策略 + 优先级 -->
        <div class="edit-card">
          <div class="edit-card-header">
            <el-icon><Setting /></el-icon>
            <span>执行设置</span>
          </div>
          <el-form :model="editForm" label-position="top" class="edit-form compact">
            <div class="form-row">
              <el-form-item label="计划优先级" class="fi-priority">
                <el-radio-group v-model="editForm.priority">
                  <el-radio-button value="high">高</el-radio-button>
                  <el-radio-button value="medium">中</el-radio-button>
                  <el-radio-button value="low">低</el-radio-button>
                </el-radio-group>
              </el-form-item>
              <el-form-item label="执行环境" class="fi-env">
                <el-select
                  v-model="editForm.environmentKey"
                  placeholder="选择执行环境"
                  clearable
                  style="width: 100%;"
                >
                  <el-option
                    v-for="env in envList"
                    :key="env.key"
                    :label="envLabel(env.key) + (env.enabled === false ? ' · 已禁用' : '')"
                    :disabled="env.enabled === false"
                    :value="env.key"
                  />
                  <template #empty>
                    <span style="color: var(--color-text-3);">当前项目暂无环境，请到「AI-测试环境」配置</span>
                  </template>
                </el-select>
              </el-form-item>
              <el-form-item label="执行策略" class="fi-strategy">
                <el-radio-group v-model="editForm.executionStrategy">
                  <el-radio-button value="serial">串行</el-radio-button>
                  <el-radio-button value="parallel">并行</el-radio-button>
                </el-radio-group>
              </el-form-item>
            </div>
          </el-form>
          <div v-if="editWarning" class="env-warning" role="status">{{ editWarning }}</div>
        </div>

        <!-- 执行范围：选择编排文件 -->
        <div class="edit-card flows-card">
          <div class="edit-card-header">
            <el-icon><Share /></el-icon>
            <span>执行范围（{{ selectedFlows.length }}）</span>
            <span class="grow" />
            <el-button type="primary" plain :icon="Plus" size="small" @click="openFlowPicker">添加编排</el-button>
          </div>

          <div v-if="!selectedFlows.length" class="flows-placeholder">
            <el-empty description="暂无编排，点击右上角按钮添加" />
          </div>

          <el-table v-else :data="selectedFlows" stripe border height="100%">
            <el-table-column type="index" label="序号" width="70" align="center" />
            <el-table-column prop="name" label="编排名称" min-width="240">
              <template #default="{ row }">
                <div class="name-cell">
                  <el-icon class="name-icon"><Connection /></el-icon>
                  <span class="name-text">{{ row.name || '(未命名)' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="节点数" width="90" align="center">
              <template #default="{ row }">
                <el-tag size="small" :type="row.nodeCount ? 'success' : 'info'" effect="plain">
                  {{ row.nodeCount }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="优先级" width="90" align="center">
              <template #default="{ row }">
                <el-tag size="small" effect="plain" :type="priorityTag(row.priority).type">
                  {{ priorityTag(row.priority).label }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="sourceFlowId" min-width="220">
              <template #default="{ row }">
                <code class="code-cell">{{ row.sourceFlowId || row.id }}</code>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="90" fixed="right" align="center">
              <template #default="{ $index }">
                <el-button size="small" link type="danger" :icon="Delete" @click="onFlowRemove($index)">移除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>

        <!-- 通知配置（V2 占位：保存但暂不发送）-->
        <div class="edit-card">
          <div class="edit-card-header clickable" @click="notifCollapsed = !notifCollapsed">
            <el-icon><Bell /></el-icon>
            <span>通知配置</span>
            <span class="grow" />
            <el-tag size="small" effect="plain" type="info">V2 接入</el-tag>
            <el-icon class="fold-arrow" :class="{ collapsed: notifCollapsed }"><ArrowDown /></el-icon>
          </div>
          <div v-show="!notifCollapsed" class="notif-block">
            <div class="notif-row">
              <span class="notif-label">通知渠道：</span>
              <el-checkbox-group v-model="editForm.notifChannels">
                <el-checkbox value="email">邮件</el-checkbox>
                <el-checkbox value="wecom">企业微信</el-checkbox>
                <el-checkbox value="feishu">飞书</el-checkbox>
              </el-checkbox-group>
            </div>
            <div class="notif-row">
              <span class="notif-label">接收人：</span>
              <el-input
                v-model="editForm.notifRecipients"
                placeholder="多个接收人用英文逗号分隔，例如 qa@example.com,dev@example.com"
                clearable
              />
            </div>
          </div>
        </div>
      </div>

      <!-- 选编排文件弹窗（仅编辑视图用） -->
      <FlowPickerDialog
        v-model:visible="pickerVisible"
        :project-id="currentProjectId"
        :selected="selectedFlows"
        @confirm="onPickerConfirm"
      />
    </template>

    <!-- ============================================================
         通用弹窗：列表 / 编辑视图都可用（必须放在 v-else-if 之外，否则
         列表模式点"立即执行"时组件未渲染，v-model:visible 设了也不会弹）
         ============================================================ -->

    <!-- 立即执行确认弹窗 -->
    <RunConfirmDialog
      v-model:visible="runConfirmVisible"
      :project-dir="currentProject?.workspacePath || ''"
      :plan-id="runTarget?.id || ''"
      :flow-count="runTarget?.flowCount || 0"
      :env-label="runTarget?.envLabel || ''"
      :notices="runTarget?.notices || []"
      :task-count="runTarget?.taskCount"
      :strategy-mode="runTarget?.strategyMode || 'serial'"
      :starting="startingRun"
      @confirm="onRunConfirm"
    />

    <!-- 实时日志查看器 -->
    <el-dialog
      v-model="logDialogVisible"
      :title="`执行日志 · ${runLogTitle}`"
      width="min(900px, 94vw)"
      :close-on-click-modal="false"
      top="5vh"
    >
      <RunLogViewer
        v-if="logDialogVisible && currentRun"
        :project-id="currentProjectId"
        :plan-id="currentRun.planId"
        :run-id="currentRun.runId"
        :initial-status="currentRun.status"
        @status-change="onRunStatusChange"
        @finished="onRunFinished"
      />
      <template #footer>
        <el-button type="primary" @click="logDialogVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- 执行记录弹窗（列表 / 编辑视图共用，数据源 AI-自动化测试报告/{计划ID}/） -->
    <PlanRunsDialog
      v-model:visible="runsDialogVisible"
      :project-id="currentProjectId"
      :plan="runsDialogPlan"
    />
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { automationPlanApi } from '../../../api/automation-plan.js'
import { envApi } from '../../../api/environment.js'
import FlowPickerDialog from '../components/FlowPickerDialog.vue'
import RunConfirmDialog from '../components/RunConfirmDialog.vue'
import PlanRunsDialog from '../components/PlanRunsDialog.vue'
import RunLogViewer from '../components/RunLogViewer.vue'
import {
  InfoFilled, Plus, Refresh, Memo, VideoPlay,
  Calendar, Edit, CopyDocument, Delete, Clock, Connection, Cpu,
  ArrowLeft, Check, ArrowRight,
  Document, Setting, Bell, Share, ArrowDown,
  Loading,
} from '@element-plus/icons-vue'

const router = useRouter()
const route = useRoute()
const projectStore = useCurrentProjectStore()
const currentProject = computed(() => projectStore.currentProject)
const currentProjectId = computed(() => projectStore.currentProjectId || '')

// ============================================================
// 视图模式
// ============================================================
const viewMode = ref('list')   // 'list' | 'edit'

// ============================================================
// 列表状态
// ============================================================
const plans = ref([])
const loading = ref(false)

// === 新增弹窗（仅 name + description）===
const createVisible = ref(false)
const creating = ref(false)
const createFormRef = ref(null)
const createForm = reactive({ name: '', description: '' })
const createRules = {
  name: [
    { required: true, message: '请输入计划名称', trigger: 'blur' },
    { min: 1, max: 200, message: '长度需在 1-200 之间', trigger: 'blur' },
  ],
  description: [
    { max: 1000, message: '不能超过 1000 字符', trigger: 'blur' },
  ],
}

// ============================================================
// 编辑视图状态
// ============================================================
const editing = ref(null)          // {id, ...} — 后端 detail 的简版
const editLoading = ref(false)
const saving = ref(false)
const basicCollapsed = ref(true)   // 基础信息默认收起（收起时标题后显示名称）
const notifCollapsed = ref(true)   // 通知默认折叠
const editForm = reactive({
  name: '',
  description: '',
  priority: 'medium',             // 'high' | 'medium' | 'low'
  environmentKey: '',             // env key
  executionStrategy: 'serial',    // 'serial' | 'parallel'
  notifChannels: [],              // ['email','wecom','feishu']
  notifRecipients: '',
})
const editRules = {
  name: [
    { required: true, message: '请输入计划名称', trigger: 'blur' },
    { min: 1, max: 200, message: '长度需在 1-200 之间', trigger: 'blur' },
  ],
  description: [
    { max: 1000, message: '不能超过 1000 字符', trigger: 'blur' },
  ],
}
const selectedFlows = ref([])      // [{id, name, nodeCount}]

// ============================================================
// 环境列表（编辑视图用）
// ============================================================
const envList = ref([])

function envLabel(key) {
  const env = envList.value.find((e) => e.key === key)
  return env ? `${env.name}（${env.key}）${env.isDefault ? ' · 项目默认' : ''}` : key
}

function priorityTag(p) {
  if (p === 'high') return { label: '高', type: 'danger' }
  if (p === 'low') return { label: '低', type: 'info' }
  return { label: '中', type: 'warning' }
}

const savedEdit = ref('')
const savedRefs = ref('')
const flowRefs = () => JSON.stringify(selectedFlows.value.map(f => f.sourceFlowFile))
const editWarning = computed(() => {
  if (!editing.value?.preflight || savedRefs.value !== flowRefs()) return ''
  const check = editing.value.preflight
  const key = editForm.environmentKey
  const missing = key ? check.missingByEnv?.[key] : check.references
  if (!missing?.length) return ''
  return `${key || '未选择环境'} 未提供编排引用的变量 ${missing.join('、')}。请检查环境变量或确认运行时会提供这些值。`
})
const editSnapshot = () => JSON.stringify([editForm, selectedFlows.value])
const dirty = computed(() => viewMode.value === 'edit' && savedEdit.value !== editSnapshot())

function planNotices(key, check) {
  const notes = []
  const current = envList.value.find(e => e.key === key)
  const preferred = envList.value.find(e => e.isDefault)
  if (key && !current) notes.push('无法确认计划环境，请检查环境列表。')
  if (current?.enabled === false) notes.push('计划指定的环境已禁用，请先更换环境。')
  if (preferred && preferred.key !== key) {
    notes.push(`项目默认环境是 ${preferred.name}（${preferred.key}），本次${key ? '按计划指定的环境执行' : '未指定环境'}，不会自动切换。`)
    const missing = check?.missingByEnv?.[preferred.key]
    if (missing?.length) notes.push(`如切换到 ${preferred.key}，需检查变量 ${missing.join('、')}。`)
  }
  const missing = key ? check?.missingByEnv?.[key] : check?.references
  if (missing?.length) notes.push(`当前环境未提供编排引用的变量 ${missing.join('、')}，请确认是否由运行时提供。`)
  if (check?.unavailableFlows?.length) notes.push(`编排不存在、不可读或无步骤：${check.unavailableFlows.join('、')}。`)
  return notes
}

async function loadEnvList() {
  if (!currentProjectId.value) {
    envList.value = []
    return
  }
  try {
    const id = currentProjectId.value
    const r = await envApi.list(id)
    if (id !== currentProjectId.value) return
    if (r.ok) envList.value = Array.isArray(r.data) ? r.data : []
    else envList.value = []
  } catch {
    envList.value = []
  }
}

// ============================================================
// 编排选择弹窗
// ============================================================
const pickerVisible = ref(false)
function openFlowPicker() {
  if (!currentProjectId.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  pickerVisible.value = true
}
function onPickerConfirm(pickedFlows) {
  selectedFlows.value = pickedFlows || []
}
function onFlowRemove(index) {
  selectedFlows.value.splice(index, 1)
}

// ============================================================
// 拉计划列表
// ============================================================
async function refreshList() {
  if (!currentProjectId.value) {
    plans.value = []
    return
  }
  loading.value = true
  try {
    const projectId = currentProjectId.value
    const r = await automationPlanApi.list(projectId)
    if (projectId !== currentProjectId.value) return
    if (r.ok) {
      plans.value = Array.isArray(r.data) ? r.data : []
      if (route.query.planId) plans.value.sort((a,b) => Number(b.id === route.query.planId) - Number(a.id === route.query.planId))
    } else {
      plans.value = []
      ElMessage.error(r.message || '加载失败')
    }
  } catch (e) {
    ElMessage.error(e?.message || '加载失败')
  } finally {
    loading.value = false
  }
}

// 周期性刷新 live 执行状态（保证别人启动的执行也能反映到本卡片上）
let liveTick = null

// 监听 currentProjectId 变化：刷新列表 + 刷环境
watch(
  () => projectStore.currentProjectId,
  (newId, oldId) => {
    if (newId === oldId) return
    plans.value = []
    envList.value = []
    liveRuns.value = new Map()
    createVisible.value = runConfirmVisible.value = false
    runTarget.value = null
    logDialogVisible.value = runsDialogVisible.value = false
    currentRun.value = runsDialogPlan.value = null
    if (newId) {
      viewMode.value = 'list'
      refreshList().then(() => refreshLiveRunningFromServer())
      loadEnvList()
    } else {
      plans.value = []
      envList.value = []
      liveRuns.value = new Map()
      viewMode.value = 'list'
    }
  }
)

onMounted(() => {
  if (currentProjectId.value) {
    refreshList().then(() => refreshLiveRunningFromServer())
    loadEnvList()
  }
  // 大项目的一轮查询可能超过 5 秒，避免定时器不断打断上一轮。
  let polling = false
  liveTick = setInterval(async () => {
    if (polling) return
    polling = true
    try { await refreshLiveRunningFromServer() }
    finally { polling = false }
  }, 5000)
})
onBeforeUnmount(() => {
  if (liveTick) clearInterval(liveTick)
})

// ============================================================
// 新增：弹窗 → 提交 → 切到编辑视图
// ============================================================
function openCreateDialog() {
  if (!currentProjectId.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  Object.assign(createForm, { name: '', description: '' })
  createVisible.value = true
  setTimeout(() => createFormRef.value?.clearValidate(), 50)
}

async function onCreateSubmit() {
  try {
    await createFormRef.value.validate()
  } catch { return }
  creating.value = true
  const projectId = currentProjectId.value
  try {
    const r = await automationPlanApi.create(currentProjectId.value, {
      name: createForm.name.trim(),
      environmentKey: projectStore.environment || null,
      description: (createForm.description || '').trim(),
    })
    if (!r.ok) {
      ElMessage.error(r.message || '创建失败')
      return
    }
    if (currentProjectId.value !== projectId) return
    createVisible.value = false
    ElMessage.success('已创建，进入编辑视图')
    await refreshList()
    // 切换到编辑视图并加载详情
    if (currentProjectId.value === projectId) await loadEditingPlan(r.data.id)
  } catch (e) {
    ElMessage.error(e?.message || '创建失败')
  } finally {
    creating.value = false
  }
}

// ============================================================
// 编辑：从列表点"编辑"→ 切到编辑视图
// ============================================================
async function onEdit(row) {
  if (!row?.id) return
  await loadEditingPlan(row.id)
}

async function loadEditingPlan(planId) {
  editLoading.value = true
  try {
    const id = currentProjectId.value
    const r = await automationPlanApi.detail(id, planId)
    if (id !== currentProjectId.value) return
    if (!r.ok) {
      ElMessage.error(r.message || '读取失败')
      return
    }
    editing.value = { id: r.data.id, preflight: r.data.preflight }
    Object.assign(editForm, {
      name: r.data.name || '',
      description: r.data.description || '',
      priority: r.data.priority || 'medium',
      environmentKey: r.data.environmentKey || '',
      executionStrategy: r.data.executionStrategy || 'serial',
      notifChannels: (r.data.notification && Array.isArray(r.data.notification.channels))
        ? [...r.data.notification.channels] : [],
      notifRecipients: (r.data.notification && r.data.notification.recipients) || '',
    })
    // 归一化 flows 到前端内部模型：{sourceFlowId, sourceFlowFile, name, priority, tags, nodeCount?}
    // nodeCount 由后端 detail 实时解析源编排返回（引用不存在时为 0）
    selectedFlows.value = (Array.isArray(r.data.flows) ? r.data.flows : []).map((f) => ({
      sourceFlowId: f.sourceFlowId || f.id || '',
      sourceFlowFile: f.sourceFlowFile || `${f.sourceFlowId || f.id}.yaml`,
      name: f.name || '',
      nodeCount: Number(f.nodeCount) || 0,
      priority: f.priority || 'medium',
      tags: Array.isArray(f.tags) ? [...f.tags] : [],
    }))
    savedRefs.value = flowRefs()
    savedEdit.value = editSnapshot()
    viewMode.value = 'edit'
  } catch (e) {
    ElMessage.error(e?.message || '读取失败')
  } finally {
    editLoading.value = false
  }
}

// ============================================================
// 保存
// ============================================================
async function onSave() {
  if (!editing.value?.id) return
  if (!editForm.name.trim()) {
    ElMessage.warning('计划名称不能为空')
    return
  }
  saving.value = true
  try {
    const body = {
      name: editForm.name.trim(),
      description: (editForm.description || '').trim(),
      priority: editForm.priority || 'medium',
      environmentKey: editForm.environmentKey || null,
      executionStrategy: editForm.executionStrategy || 'serial',
      flows: selectedFlows.value.map((f) => ({
        sourceFlowId: f.sourceFlowId || f.id,
        sourceFlowFile: f.sourceFlowFile || `${f.sourceFlowId || f.id}.yaml`,
        name: f.name || '',
        priority: f.priority || 'medium',
        tags: Array.isArray(f.tags) ? f.tags : [],
      })),
      notification: {
        channels: editForm.notifChannels || [],
        recipients: (editForm.notifRecipients || '').trim(),
      },
    }
    const r = await automationPlanApi.update(currentProjectId.value, editing.value.id, body)
    if (!r.ok) {
      ElMessage.error(r.message || '保存失败')
      return
    }
    ElMessage.success('已保存')
    await refreshList()
    viewMode.value = 'list'
    editing.value = null
  } catch (e) {
    ElMessage.error(e?.message || '保存失败')
  } finally {
    saving.value = false
  }
}

function onEditCancel() {
  editing.value = null
  viewMode.value = 'list'
}

// ============================================================
// 复制 / 删除
// ============================================================
async function onDuplicate(row) {
  if (!row?.id) return
  try {
    const r = await automationPlanApi.duplicate(currentProjectId.value, row.id)
    if (!r.ok) {
      ElMessage.error(r.message || '复制失败')
      return
    }
    ElMessage.success(`已复制为「${r.data?.name || row.name}」`)
    refreshList()
  } catch (e) {
    ElMessage.error(e?.message || '复制失败')
  }
}

async function onDelete(row) {
  if (!row?.id) return
  try {
    await ElMessageBox.confirm(
      `确定要删除计划「${row.name || row.id}」吗？对应的目录及 meta.yaml 会被永久删除。`,
      '删除计划',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' },
    )
  } catch { return }
  try {
    const r = await automationPlanApi.remove(currentProjectId.value, row.id)
    if (!r.ok) {
      ElMessage.error(r.message || '删除失败')
      return
    }
    ElMessage.success('已删除')
    refreshList()
  } catch (e) {
    ElMessage.error(e?.message || '删除失败')
  }
}

// ============================================================
// 立即执行 + 实时日志
// ============================================================
const runConfirmVisible = ref(false)
const startingRun = ref(false)
const runTarget = ref(null)             // {id, flowCount, envLabel, strategyMode}
const startingPlanId = ref('')          // 列表卡片：调用 /run 接口中的那个 id（loading 转圈）
const liveRuns = ref(new Map()) // 计划 ID → 最新一条排队或执行中的记录
let liveVersion = 0

function openLiveLog(planId) {
  currentRun.value = { ...liveRuns.value.get(planId), planId }
  logDialogVisible.value = true
}

function onRunStatusChange(status) {
  const run = currentRun.value
  if (!run) return
  run.status = status
  if (liveRuns.value.get(run.planId)?.runId === run.runId) liveRuns.value.set(run.planId, { ...run })
}
const logDialogVisible = ref(false)
const currentRun = ref(null)            // {planId, runId, status}

const runLogTitle = computed(() => {
  if (!currentRun.value) return ''
  const plan = plans.value.find((p) => p.id === currentRun.value.planId)
  return `${plan?.name || currentRun.value.planId} · ${currentRun.value.runId}`
})

/** 某计划是否处于"实时执行中"（用于卡片 badge + 按钮禁用） */
function isPlanLiveRunning(planId) {
  return liveRuns.value.has(planId) || startingPlanId.value === planId
}

/** 记录按时间倒序，保留每个计划最新的活动记录。 */
async function refreshLiveRunningFromServer() {
  const version = ++liveVersion
  if (!currentProjectId.value) {
    liveRuns.value = new Map()
    return
  }
  const projectId = currentProjectId.value
  const next = new Map()
  for (const p of plans.value) {
    if (currentProjectId.value !== projectId || version !== liveVersion) return
    if (liveRuns.value.has(p.id)) next.set(p.id, liveRuns.value.get(p.id))
    try {
      const r = await automationPlanApi.listRuns(currentProjectId.value, p.id)
      if (r.ok && Array.isArray(r.data)) {
        const run = r.data.find(item => ['queued', 'running'].includes(item.status))
        if (run) next.set(p.id, run)
        else next.delete(p.id)
      }
    } catch {
      /* 单 plan 拉失败不阻塞其它 */
    }
  }
  if (projectId === currentProjectId.value && version === liveVersion) liveRuns.value = next
}

async function openRunConfirm(target) {
  if (!target?.id) return
  if (isPlanLiveRunning(target.id)) {
    ElMessage.warning('该计划正在执行中，请先等待或取消')
    return
  }
  const projectId = currentProjectId.value
  if (dirty.value) {
    ElMessage.warning('计划有未保存的修改，请先保存再执行，以免使用旧配置。')
    return
  }
  let check
  let envKey = ''
  let strategy = 'serial'
  let flowCount = 0
  try {
    const [r] = await Promise.all([automationPlanApi.detail(projectId, target.id), loadEnvList()])
    if (!r.ok) throw new Error(r.message || '读取计划失败')
    envKey = r.data.environmentKey || ''
    strategy = r.data.executionStrategy || 'serial'
    flowCount = (r.data.flows || []).length
    check = r.data.preflight
  } catch (e) {
    ElMessage.error(e?.message || '读取计划失败，请稍后重试')
    return
  }
  if (currentProjectId.value !== projectId) return
  if (!flowCount) {
    ElMessage.warning('当前计划没有选编排，无法执行')
    return
  }
  runTarget.value = {
    id: target.id,
    flowCount,
    envLabel: envLabel(envKey),
    notices: planNotices(envKey, check),
    taskCount: check?.taskCount,
    strategyMode: strategy,
  }
  runConfirmVisible.value = true
}

async function onRunConfirm({ skillsDir, systemPrompt }) {
  if (!runTarget.value) return
  const projectId = currentProjectId.value
  startingRun.value = true
  startingPlanId.value = runTarget.value.id
  try {
    const r = await automationPlanApi.run(currentProjectId.value, runTarget.value.id, {
      skillsDir,
      systemPrompt,
    })
    if (currentProjectId.value !== projectId || !runTarget.value) return
    if (!r.ok) {
      ElMessage.error(r.message || '启动失败')
      return
    }
    ElMessage.success(r.data.status === 'queued' ? '已加入执行队列' : '已启动执行')
    runConfirmVisible.value = false
    currentRun.value = {
      planId: runTarget.value.id,
      runId: r.data.runId,
      status: r.data.status || 'running',
    }
    // 标记为 live running（直到 RunLogViewer 发 finished）
    liveVersion++
    liveRuns.value.set(runTarget.value.id, { ...currentRun.value })
    logDialogVisible.value = true
  } catch (e) {
    ElMessage.error(e?.message || '启动失败')
  } finally {
    startingRun.value = false
    startingPlanId.value = ''
  }
}

function onRunFinished({ status }) {
  // 清掉该计划的 live 标记
  if (currentRun.value?.planId) {
    liveRuns.value.delete(currentRun.value.planId)
  }
  if (currentRun.value) currentRun.value.status = status
  ElMessage[status === 'completed' ? 'success' : status === 'failed' ? 'error' : status === 'cancelled' ? 'warning' : 'warning'](
    `执行${status === 'completed' ? '成功' : status === 'failed' ? '失败' : status === 'cancelled' ? '已取消' : '已结束'}`
  )
  // 异步刷新列表 + live 状态（不影响执行按钮可点）
  refreshList()
  refreshLiveRunningFromServer()
}

// ============================================================
// 执行记录弹窗（数据源：AI-自动化测试报告/{计划ID}/）
// ============================================================
const runsDialogVisible = ref(false)
const runsDialogPlan = ref(null)

function openRunListOf(plan) {
  if (!plan?.id) return
  // 编辑视图下 editing 只有 id，名称从 editForm / 列表兜底
  const name = plan.name
    || editForm.name
    || plans.value.find((p) => p.id === plan.id)?.name
    || ''
  runsDialogPlan.value = { id: plan.id, name }
  runsDialogVisible.value = true
}

function goRunDetail(run) {
  logDialogVisible.value = false
  router.push({
    name: 'AutomationPlanRunDetail',
    params: { planId: run.planId, runId: run.runId },
  })
}

/** 用户手动关闭日志弹窗时，自动修正 live 状态以免卡片"执行中"卡住 */
watch(logDialogVisible, (v) => {
  if (!v && currentRun.value?.planId) {
    refreshLiveRunningFromServer()
  }
})

// ============================================================
// 工具
// ============================================================
function formatTime(ms) {
  if (!ms) return '-'
  const d = new Date(ms)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

function goProjectCenter() {
  router.push({ name: 'ProjectCenterList' })
}
</script>

<style scoped>
/* ============================================================
   列表视图样式
   ============================================================ */
/* 操作栏：标题 + 提示（左） / 按钮组（右），细分割线（与项目中心同款） */
.page-action-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px 16px;
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border);
}
.page-title-area {
  display: flex;
  align-items: baseline;
  gap: 16px;
  min-width: 0;
  flex-wrap: wrap;
}
.page-title {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: var(--color-text);
  display: flex;
  align-items: baseline;
  gap: 10px;
}
.page-title .count {
  font-size: 13px;
  font-weight: 400;
  color: var(--color-text-3);
}
/* 标题旁的「!」提示图标：悬停显示 tooltip */
.page-title .hint-icon {
  font-size: 16px;
  color: var(--color-text-3);
  cursor: help;
  transition: var(--transition);
}
.page-title .hint-icon:hover { color: var(--color-primary); }
.right-actions { display: flex; gap: 8px; flex-shrink: 0; margin-left: auto; }

.empty-tip { padding: 60px 0; text-align: center; }

/* ================= 卡片网格（与 Skill 中心一致） ================= */
.plan-body { min-height: 160px; }

.plan-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(360px, 100%), 1fr));
  gap: 20px;
  padding-bottom: 40px;
}

.plan-card {
  display: flex;
  flex-direction: column;
  padding: 20px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--bg-surface);
  box-shadow: var(--shadow-sm);
  transition: var(--transition);
  height: 100%;          /* 同一行卡片等高 */
}
.plan-card:hover {
  border-color: var(--color-border-glow);
  box-shadow: var(--shadow);
  transform: translateY(-2px);
}
.plan-card.is-running { border-color: rgba(251, 191, 36, 0.45); }

/* 卡片头：图标 + 标题 + 状态 tag */
.card-head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 12px;
}
.card-icon {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius);
  background: var(--bg-surface-2);
  border: 1px solid var(--color-border);
  color: var(--color-text-2);
  font-size: 16px;
}
.card-title {
  margin: 0;
  flex: 1;
  min-width: 0;
  font-size: 15px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--color-text);
  word-break: break-all;
  /* 标题最多两行 */
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* 卡片描述：最多两行，超出省略 */
.card-desc {
  margin: 0 0 16px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--color-text-2);
  flex-grow: 1;          /* 占满剩余空间，把底部推下去 */
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* 卡片底部：元信息 + 操作 */
.card-footer {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  justify-content: space-between;
  gap: 12px;
  padding-top: 16px;
  border-top: 1px dashed var(--color-border);
}
.meta-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--color-text-3);
  min-width: 0;
}
.meta-row {
  display: flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
  overflow: hidden;
}
.meta-row > span {
  overflow: hidden; text-overflow: ellipsis;
}
.meta-icon { font-size: 12px; flex-shrink: 0; }
.meta-row b {
  color: var(--color-primary);
  font-weight: 700;
  margin: 0 2px;
}

/* 极简图标操作按钮 */
.actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 4px;
  flex-shrink: 0;
}
.action-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  padding: 0;
  border-radius: 6px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--color-text-3);
  cursor: pointer;
  font-size: 16px;
  transition: var(--transition);
}
.action-btn.labeled { width: auto; padding: 0 4px; gap: 4px; font-size: 13px; color: var(--color-text-2); }
.action-btn.run { color: var(--color-primary); background: var(--bg-hover); }
.action-btn:hover {
  background: var(--bg-surface-2);
  border-color: var(--color-border);
  color: var(--color-text);
}
.action-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}
.action-btn:disabled:hover {
  background: transparent;
  border-color: transparent;
  color: var(--color-text-3);
}
/* 立即执行：琥珀色悬停 */
.action-btn.run:hover {
  background: rgba(251, 191, 36, 0.12);
  border-color: rgba(251, 191, 36, 0.35);
  color: var(--el-color-warning);
}
.action-btn.danger:hover {
  background: rgba(244, 63, 94, 0.12);
  border-color: rgba(244, 63, 94, 0.35);
  color: var(--color-danger);
}
.spin-icon { animation: live-spin 1.1s linear infinite; }

/* 执行中 badge（带旋转动画） */
.live-tag {
  display: inline-flex; align-items: center; gap: 3px;
  font-size: 11px;
  flex-shrink: 0;
}
.live-icon {
  animation: live-spin 1.1s linear infinite;
}
@keyframes live-spin {
  from { transform: rotate(0deg); }
  to   { transform: rotate(360deg); }
}

/* ============================================================
   编辑视图样式
   ============================================================ */
.edit-page {
  display: flex; flex-direction: column;
  flex: 1; min-height: 0;
  gap: 12px;
}

.edit-card {
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  padding: 12px 16px;
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}
.edit-card-header {
  display: flex; align-items: center; gap: 8px;
  font-size: 13.5px; font-weight: 600;
  color: var(--color-text);
  padding-bottom: 6px;
  margin-bottom: 8px;
  border-bottom: 1px solid var(--color-border);
}
.edit-card-header .el-icon { color: var(--color-primary); }
.edit-card-header .grow { flex: 1; }
.edit-form { width: 100%; }

.edit-card-header.clickable {
  cursor: pointer;
  user-select: none;
}
.edit-card-header .basic-brief {
  margin-left: 6px;
  font-size: 13px; font-weight: 500;
  color: var(--color-text-2);
  max-width: 55%;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.edit-card-header .fold-arrow {
  color: var(--color-text-3);
  transition: transform 150ms;
}
.edit-card-header .fold-arrow.collapsed { transform: rotate(-90deg); }

.edit-form.compact .el-form-item { margin-bottom: 12px; }
.edit-form.compact .el-form-item:last-child { margin-bottom: 0; }

.edit-form .form-row {
  display: flex; align-items: flex-start; gap: 16px;
}
.edit-form .fi-priority { width: 220px; flex-shrink: 0; }
.env-warning {
  margin: 0 16px 12px; padding: 8px 12px; font-size: 13px; line-height: 1.6;
  color: var(--color-text); background: rgba(230, 162, 60, .09);
  border-left: 3px solid var(--el-color-warning); overflow-wrap: anywhere;
}
.edit-form .fi-env { flex: 1; min-width: 0; }
.edit-form .fi-strategy { width: 200px; flex-shrink: 0; }

/* 基础信息：名称 + ID 一行 */
.basic-row {
  display: flex; align-items: flex-start; gap: 16px;
}
.basic-row .fi-name { flex: 1; min-width: 0; }
.basic-row .fi-id { flex-shrink: 0; max-width: 45%; }
.basic-row .fi-id :deep(.el-form-item__content) { line-height: 32px; }

.id-mono {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--color-text-2);
  word-break: break-all;
}

/* 通知块 */
.notif-block {
  display: flex; flex-direction: column; gap: 10px;
  padding-top: 4px;
}
.notif-row {
  display: flex; align-items: center; gap: 12px;
  font-size: 13px;
}
.notif-label {
  width: 76px;
  color: var(--color-text-2);
  flex-shrink: 0;
}

/* 编排列表 */
.flows-card {
  flex: 1; min-height: 0;
  display: flex; flex-direction: column;
}
.flows-card .edit-card-header { flex-shrink: 0; }
.flows-placeholder { padding: 16px 0 8px; }
.flows-card .el-table {
  flex: 1; min-height: 0;
}

.name-cell { display: flex; align-items: center; gap: 8px; }
.name-icon { color: var(--color-primary); }
.name-text { font-weight: 500; color: var(--color-text); }
.code-cell {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--color-primary);
  background: rgba(0, 212, 255, 0.06);
  padding: 1px 6px;
  border-radius: 3px;
}
</style>
