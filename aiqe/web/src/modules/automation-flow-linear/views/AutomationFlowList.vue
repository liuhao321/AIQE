<template>
  <div class="page-container af-page">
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
            文件流程
            <span class="count">共 {{ flows.length }} 个编排</span>
            <el-tooltip placement="bottom" effect="dark" popper-class="action-hint-popper">
              <template #content>
                <span v-if="currentProject">当前项目 {{ currentProject.name }}</span>
                <span v-else>共 {{ flows.length }} 个编排</span>
              </template>
              <el-icon class="hint-icon"><InfoFilled /></el-icon>
            </el-tooltip>
          </h1>
        </div>
        <div class="right-actions">
          <el-button v-if="flows.length" @click="router.push({ name: 'AutomationPlan' })">前往测试计划</el-button>
          <el-button :icon="Refresh" :loading="loading" @click="refreshList" :disabled="!currentProjectId">刷新</el-button>
          <el-button type="primary" :icon="Plus" @click="openCreateDialog" :disabled="!currentProjectId">新增编排</el-button>
        </div>
      </div>

      <div class="table-card" v-loading="loading">
        <el-table
          v-if="flows.length"
          :data="flows"
          stripe
          border
          height="100%"
        >
          <el-table-column prop="name" label="编排名称" min-width="220" show-overflow-tooltip>
            <template #default="{ row }">
              <div class="name-cell">
                <el-icon class="name-icon"><Connection /></el-icon>
                <span class="name-text">{{ row.name || '(未命名)' }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="description" label="说明" min-width="240">
            <template #default="{ row }">
              <span class="desc-text">{{ row.description || '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="nodeCount" label="节点数" width="100" align="center">
            <template #default="{ row }">
              <el-tag size="small" :type="row.nodeCount ? 'success' : 'info'" effect="plain">
                {{ row.nodeCount }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="更新时间" width="180">
            <template #default="{ row }">{{ formatTime(row.updatedAt) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="360" fixed="right">
            <template #default="{ row }">
              <div class="row-actions">
                <el-button size="small" :icon="View" @click="onView(row)">查看</el-button>
                <el-button size="small" :icon="Edit" @click="onEdit(row)">编辑</el-button>
                <el-button size="small" :icon="CopyDocument" @click="onDuplicate(row)" :loading="duplicatingId === row.id">复制</el-button>
                <el-button size="small" type="danger" :icon="Delete" @click="onDelete(row)">删除</el-button>
              </div>
            </template>
          </el-table-column>
        </el-table>

        <el-empty v-else-if="!loading" description="在新增编排中添加自动化用例，按执行顺序排列。">
          <el-button @click="router.push({ name: 'Workspace', query: { folder: 'AI-测试用例' } })">查看并同步手工用例</el-button>
        </el-empty>
      </div>

      <!-- 新增弹窗 -->
      <el-dialog
        v-model="createVisible"
        title="新增编排"
        width="520px"
        :close-on-click-modal="false"
        @closed="onCreateDialogClosed"
      >
        <el-form
          ref="createFormRef"
          :model="createForm"
          :rules="createRules"
          label-position="top"
        >
          <el-form-item label="编排名称" prop="name" required>
            <el-input
              v-model="createForm.name"
              placeholder="例如：登录成功 → 实现搜索功能"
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
              placeholder="可选，简要描述该编排的用途"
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

      <!-- 查看详情弹窗 -->
      <el-dialog
        v-model="detailVisible"
        title="编排详情"
        width="640px"
        :close-on-click-modal="false"
      >
        <div v-if="detail" v-loading="detailLoading" class="detail-body">
          <el-descriptions :column="1" border>
            <el-descriptions-item label="编排名称">
              {{ detail.name || '(未命名)' }}
            </el-descriptions-item>
            <el-descriptions-item label="优先级">
              <el-tag size="small" type="info" effect="plain">{{ detail.priority }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="说明">{{ detail.description || '—' }}</el-descriptions-item>
            <el-descriptions-item label="标签">
              <template v-if="(detail.tags || []).length">
                <el-tag
                  v-for="t in detail.tags"
                  :key="t"
                  size="small"
                  effect="plain"
                  class="tag-item"
                >{{ t }}</el-tag>
              </template>
              <span v-else>—</span>
            </el-descriptions-item>
            <el-descriptions-item label="节点数">{{ detail.nodeCount }}</el-descriptions-item>
            <el-descriptions-item label="更新时间">{{ formatTime(detail.updatedAt) }}</el-descriptions-item>
            <el-descriptions-item label="ID">
              <code class="mono">{{ detail.id }}</code>
            </el-descriptions-item>
          </el-descriptions>
          <div class="hint">
            <el-icon><InfoFilled /></el-icon>
            节点编辑功能开发中。当前仅展示摘要，文件内容可在工作空间页查看。
          </div>
        </div>
      </el-dialog>
    </template>

    <!-- ============================================================
         编辑模式
         ============================================================ -->
    <template v-else-if="viewMode === 'edit' && editing">
      <div class="edit-page" v-loading="editLoading">

        <!-- 基础信息（可折叠，默认收起；收起时标题后显示编排名称）-->
        <div class="edit-card">
          <div class="edit-card-header clickable" @click="basicCollapsed = !basicCollapsed">
            <el-icon><Document /></el-icon>
            <span>基础信息</span>
            <span
              v-if="basicCollapsed && editForm.name"
              class="basic-brief"
              :title="editForm.name"
            >{{ editForm.name }}</span>
            <span class="grow" />
            <el-button size="small" :icon="ArrowLeft" @click.stop="onEditCancel">返回列表</el-button>
            <el-button size="small" type="primary" :icon="Check" :loading="saving" @click.stop="onSave">保存</el-button>
            <el-icon class="fold-arrow" :class="{ collapsed: basicCollapsed }"><ArrowDown /></el-icon>
          </div>
          <el-form
            v-show="!basicCollapsed"
            ref="editFormRef"
            :model="editForm"
            :rules="editRules"
            label-position="top"
            class="edit-form compact"
          >
            <div class="form-row">
              <el-form-item label="编排名称" prop="name" required class="fi-name">
                <el-input
                  v-model="editForm.name"
                  placeholder="请输入编排名称"
                  maxlength="200"
                  show-word-limit
                  clearable
                />
              </el-form-item>
              <el-form-item label="用例等级" class="fi-priority">
                <el-select v-model="editForm.priority" class="priority-select">
                  <el-option label="高" value="high" />
                  <el-option label="中" value="medium" />
                  <el-option label="低" value="low" />
                </el-select>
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
                placeholder="可选，简要描述该编排的用途"
                maxlength="1000"
                show-word-limit
              />
            </el-form-item>
          </el-form>
        </div>

        <!-- 节点：左侧基础信息列表 + 右侧编辑面板 -->
        <div class="edit-card nodes-card">
          <div class="edit-card-header">
            <el-icon><Share /></el-icon>
            <span>节点（{{ tasks.length }}）</span>
            <span class="grow" />
            <el-button type="primary" plain :icon="Plus" @click="openNodeAddDialog" size="small">添加节点</el-button>
          </div>

          <div v-if="tasks.length === 0" class="nodes-placeholder">
            <el-empty description="暂无节点，点击右上角按钮添加">
              <el-button type="primary" plain :icon="Plus" @click="openNodeAddDialog">添加节点</el-button>
            </el-empty>
          </div>

          <div v-else class="node-master-detail">
            <!-- 左：节点基础信息列表 -->
            <aside class="node-side">
              <div
                v-for="(node, idx) in tasks"
                :key="`${editing.id}-n-${idx}`"
                class="node-side-item"
                :class="[nodeClass(node), { active: selectedNodeIdx === idx }]"
                @click="selectNode(idx)"
              >
                <div class="side-item-top">
                  <span class="side-idx">{{ idx + 1 }}</span>
                  <el-tag
                    size="small"
                    :type="isFunctionNode(node) ? 'primary' : 'success'"
                    effect="plain"
                  >{{ isFunctionNode(node) ? '函数' : '用例' }}</el-tag>
                  <span class="grow" />
                  <span class="side-ops" @click.stop>
                    <el-tooltip content="上移" placement="top">
                      <el-button size="small" link :icon="Top" :disabled="idx === 0" @click="onNodeMove(idx, -1)" />
                    </el-tooltip>
                    <el-tooltip content="下移" placement="top">
                      <el-button size="small" link :icon="Bottom" :disabled="idx === tasks.length - 1" @click="onNodeMove(idx, 1)" />
                    </el-tooltip>
                    <el-tooltip content="删除" placement="top">
                      <el-button size="small" link type="danger" :icon="Delete" @click="onNodeDelete(idx)" />
                    </el-tooltip>
                  </span>
                </div>
                <div class="side-title">{{ node.title || '(未命名)' }}</div>
                <div class="side-source"><code>{{ node.source_id }}</code></div>
              </div>
            </aside>

            <!-- 右：节点编辑面板 -->
            <main class="node-detail">
              <NodeEditPanel :node="selectedNode" :project-id="currentProjectId" />
            </main>
          </div>
        </div>
      </div>

      <!-- ============================================================
           添加节点弹窗（V4：动态函数 / 测试用例 二选一）
           ============================================================ -->
      <el-dialog
        v-model="nodeAddVisible"
        title="添加节点"
        width="960px"
        :close-on-click-modal="false"
        @closed="onNodeAddDialogClosed"
        top="5vh"
      >
        <!-- 节点类型选择 -->
        <div class="node-type-picker">
          <el-radio-group v-model="nodeAddType" @change="onNodeAddTypeChange">
            <el-radio-button value="function">
              <el-icon><MagicStick /></el-icon> 动态函数
            </el-radio-button>
            <el-radio-button value="testcase">
              <el-icon><DocumentChecked /></el-icon> 测试用例
            </el-radio-button>
          </el-radio-group>
          <span class="grow" />
          <span class="type-tip" v-if="nodeAddType === 'function'">
            数据源：<code>AI-动态函数管理/</code>
          </span>
          <span class="type-tip" v-else>
            数据源：<code>AI-自动化测试用例/</code>
          </span>
        </div>

        <!-- 动态函数：复用原 2 列 UI -->
        <div v-if="nodeAddType === 'function'" class="node-add-layout" v-loading="nodeAddLoading">
          <aside class="node-add-side">
            <div class="side-header">
              <el-icon><FolderOpened /></el-icon>
              <span>类型</span>
            </div>
            <ul class="type-tree">
              <li
                class="type-item"
                :class="{ active: fnAddSelectedType === '' }"
                @click="fnAddSelectedType = ''; fnAddPage = 1"
              >
                <el-icon><Files /></el-icon>
                <span>全部</span>
                <el-tag size="small" effect="plain" type="info" class="ml-auto">{{ fnAll.length }}</el-tag>
              </li>
              <li
                v-for="t in fnTypes"
                :key="t.name"
                class="type-item"
                :class="{ active: fnAddSelectedType === t.name, 'is-preset': t.isPreset }"
                @click="fnAddSelectedType = t.name; fnAddPage = 1"
              >
                <el-icon><FolderOpened /></el-icon>
                <span>{{ t.name }}</span>
                <el-tag size="small" effect="plain" type="info" class="ml-auto">{{ t.count }}</el-tag>
              </li>
              <li v-if="!fnTypes.length" class="type-empty">暂无类型</li>
            </ul>
          </aside>
          <main class="node-add-main">
            <div class="main-header">
              <el-input
                v-model="fnAddKeyword"
                placeholder="搜索函数代码 / 名称 / 描述"
                clearable
                @input="fnAddPage = 1"
                class="search-input"
              >
                <template #prefix><el-icon><Search /></el-icon></template>
              </el-input>
              <span class="grow" />
              <span class="count-tip">
                已选 <b>{{ fnAddChecked.length }}</b> 个
                <template v-if="fnAddSelectedType">· 类型「<b>{{ fnAddSelectedType }}</b>」</template>
              </span>
            </div>

            <el-table
              ref="fnAddTableRef"
              :data="fnAddPaged"
              stripe
              border
              height="100%"
              @selection-change="onFnAddSelectionChange"
              :row-key="(row) => `${row.type}::${row.code}`"
            >
              <el-table-column type="selection" width="48" />
              <el-table-column prop="code" label="函数代码" min-width="170">
                <template #default="{ row }">
                  <code class="code-cell">{{ row.code }}</code>
                </template>
              </el-table-column>
              <el-table-column prop="name" label="函数名称" min-width="180" />
              <el-table-column label="入参/出参" width="100" align="center">
                <template #default="{ row }">
                  <span class="io-counts">
                    {{ (row.inputs || []).length }} / {{ (row.outputs || []).length }}
                  </span>
                </template>
              </el-table-column>
              <el-table-column label="状态" width="90" align="center">
                <template #default="{ row }">
                  <el-tag v-if="row.enabled" type="success" size="small">启用</el-tag>
                  <el-tag v-else type="info" size="small">禁用</el-tag>
                </template>
              </el-table-column>
            </el-table>

            <div class="pager-bar">
              <el-pagination
                layout="prev, pager, next, total, jumper"
                :total="fnAddFiltered.length"
                :page-size="fnAddPageSize"
                :current-page="fnAddPage"
                @current-change="(p) => (fnAddPage = p)"
                small
              />
            </div>
          </main>
        </div>

        <!-- 测试用例：同样的 2 列 UI，但数据从 testcase API 取 -->
        <div v-else class="node-add-layout" v-loading="nodeAddLoading">
          <aside class="node-add-side">
            <div class="side-header">
              <el-icon><FolderOpened /></el-icon>
              <span>类型</span>
            </div>
            <ul class="type-tree">
              <li
                v-for="t in caseTypes"
                :key="t.name"
                class="type-item"
                :class="{ active: caseAddSelectedType === t.name }"
                @click="caseAddSelectedType = t.name; caseAddPage = 1"
              >
                <el-icon><FolderOpened /></el-icon>
                <span>{{ t.name }}</span>
                <el-tag size="small" effect="plain" type="info" class="ml-auto">{{ t.count }}</el-tag>
              </li>
              <li v-if="!caseTypes.length" class="type-empty">
                AI-自动化测试用例/ 目录不存在或为空
              </li>
            </ul>
          </aside>
          <main class="node-add-main">
            <div class="main-header">
              <el-input
                v-model="caseAddKeyword"
                placeholder="搜索用例标题 / 优先级 / ID"
                clearable
                @input="caseAddPage = 1"
                class="search-input"
              >
                <template #prefix><el-icon><Search /></el-icon></template>
              </el-input>
              <span class="grow" />
              <span class="count-tip">
                <template v-if="caseAddSelectedType">
                  类型「<b>{{ caseAddSelectedType }}</b>」· 已选 <b>{{ caseAddChecked.length }}</b>
                </template>
                <template v-else>
                  请先在左侧选择类型
                </template>
              </span>
            </div>

            <el-table
              ref="caseAddTableRef"
              :data="caseAddPaged"
              stripe
              border
              height="100%"
              @selection-change="onCaseAddSelectionChange"
              :row-key="(row) => row.case_id"
            >
              <el-table-column type="selection" width="48" />
              <el-table-column label="用例标题" min-width="240">
                <template #default="{ row }">
                  <span class="case-title-cell">{{ row.case_title }}</span>
                </template>
              </el-table-column>
              <el-table-column prop="case_priority" label="优先级" width="80">
                <template #default="{ row }">
                  <el-tag size="small" :type="priorityType(row.case_priority)" effect="plain">
                    {{ row.case_priority }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="case_id" label="ID" width="180">
                <template #default="{ row }">
                  <code class="code-cell">{{ row.case_id.slice(0, 8) }}…</code>
                </template>
              </el-table-column>
            </el-table>

            <div class="pager-bar">
              <el-pagination
                layout="prev, pager, next, total, jumper"
                :total="caseAddFiltered.length"
                :page-size="caseAddPageSize"
                :current-page="caseAddPage"
                @current-change="(p) => (caseAddPage = p)"
                small
              />
            </div>
          </main>
        </div>

        <template #footer>
          <el-button @click="nodeAddVisible = false">取消</el-button>
          <el-button
            type="primary"
            :disabled="!canConfirmAdd"
            @click="onNodeAddConfirm"
          >
            确定（{{ pickedCount }}）
          </el-button>
        </template>
      </el-dialog>

    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Connection, Refresh, Plus, InfoFilled, View, Edit, Delete, CopyDocument,
  ArrowLeft, Check, Document, Share,
  FolderOpened, Files, Search, MagicStick, DocumentChecked,
  Top, Bottom, ArrowDown,
} from '@element-plus/icons-vue'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { automationFlowApi } from '../../../api/automation-flow.js'
import { funcTypeApi, functionApi } from '../../../api/function.js'
import { testcaseApi } from '../../../api/testcase.js'
import NodeEditPanel from '../components/NodeEditPanel.vue'

const router = useRouter()
const projectStore = useCurrentProjectStore()
const currentProject = computed(() => projectStore.currentProject)
const currentProjectId = computed(() => projectStore.currentProjectId || '')

// === 视图模式 ===
const viewMode = ref('list')   // 'list' | 'edit'

// === 列表状态 ===
const flows = ref([])
const loading = ref(false)

// === 复制中按钮 ===
const duplicatingId = ref('')

// === 新增弹窗 ===
const createVisible = ref(false)
const creating = ref(false)
const createFormRef = ref(null)
const createForm = reactive({ name: '', description: '' })
const createRules = {
  name: [
    { required: true, message: '请输入编排名称', trigger: 'blur' },
    { min: 1, max: 200, message: '长度需在 1-200 之间', trigger: 'blur' },
  ],
  description: [
    { max: 1000, message: '不能超过 1000 字符', trigger: 'blur' },
  ],
}

// === 查看详情弹窗 ===
const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref(null)

// === 编辑视图状态 ===
const editing = ref(null)
const editLoading = ref(false)
const saving = ref(false)
const editFormRef = ref(null)
const editForm = reactive({ name: '', description: '', priority: 'medium' })
// 基础信息面板折叠状态（默认收起，收起时标题后显示编排名称）
const basicCollapsed = ref(true)
const editRules = {
  name: [
    { required: true, message: '请输入编排名称', trigger: 'blur' },
    { min: 1, max: 200, message: '长度需在 1-200 之间', trigger: 'blur' },
  ],
  description: [
    { max: 1000, message: '不能超过 1000 字符', trigger: 'blur' },
  ],
}
const tasks = computed(() => {
  if (!editing.value?.case_flows || editing.value.case_flows.length === 0) return []
  const cf = editing.value.case_flows[0]
  return cf?.tasks || []
})

// === 节点类型判断（卡片视觉区分用）===
function isFunctionNode(node) {
  return node?.type === 'dynamic-function'
}
function nodeClass(node) {
  return isFunctionNode(node) ? 'node-card-fn' : 'node-card-case'
}

// === 添加节点弹窗（V4：双类型）===
const nodeAddVisible = ref(false)
const nodeAddType = ref('function')   // 'function' | 'testcase'
const nodeAddLoading = ref(false)

// --- 动态函数侧状态 ---
const fnAddTableRef = ref(null)
const fnTypes = ref([])
const fnAll = ref([])
const fnAddSelectedType = ref('')
const fnAddKeyword = ref('')
const fnAddPage = ref(1)
const fnAddPageSize = ref(10)
const fnAddChecked = ref([])
const fnAddFiltered = computed(() => {
  let list = fnAll.value
  if (fnAddSelectedType.value) list = list.filter(f => f.type === fnAddSelectedType.value)
  const k = (fnAddKeyword.value || '').trim().toLowerCase()
  if (k) {
    list = list.filter(f =>
      (f.code || '').toLowerCase().includes(k) ||
      (f.name || '').toLowerCase().includes(k) ||
      (f.description || '').toLowerCase().includes(k)
    )
  }
  return list
})
const fnAddPaged = computed(() => {
  const start = (fnAddPage.value - 1) * fnAddPageSize.value
  return fnAddFiltered.value.slice(start, start + fnAddPageSize.value)
})

// --- 测试用例侧状态 ---
const caseAddTableRef = ref(null)
const caseTypes = ref([])
const caseAll = ref([])
const caseAddSelectedType = ref('')
const caseAddKeyword = ref('')
const caseAddPage = ref(1)
const caseAddPageSize = ref(10)
const caseAddChecked = ref([])
const caseAddFiltered = computed(() => {
  let list = caseAll.value
  if (caseAddSelectedType.value) list = list.filter(c => c.case_type === caseAddSelectedType.value)
  const k = (caseAddKeyword.value || '').trim().toLowerCase()
  if (k) {
    list = list.filter(c =>
      (c.case_title || '').toLowerCase().includes(k) ||
      (c.case_id || '').toLowerCase().includes(k) ||
      (c.case_priority || '').toLowerCase().includes(k)
    )
  }
  return list
})
const caseAddPaged = computed(() => {
  const start = (caseAddPage.value - 1) * caseAddPageSize.value
  return caseAddFiltered.value.slice(start, start + caseAddPageSize.value)
})

// === 节点 master-detail：左侧选中，右侧 NodeEditPanel 内联编辑 ===
const selectedNodeIdx = ref(0)
const selectedNode = computed(() => tasks.value[selectedNodeIdx.value] || null)
function selectNode(idx) {
  selectedNodeIdx.value = idx
}
function clampSelection() {
  if (selectedNodeIdx.value > tasks.value.length - 1) {
    selectedNodeIdx.value = Math.max(0, tasks.value.length - 1)
  }
}

// === 工具 ===
function formatTime(ts) {
  if (!ts) return '-'
  const d = new Date(ts)
  const p = (n) => (n < 10 ? '0' + n : '' + n)
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

function priorityType(p) {
  if (p === 'P0') return 'danger'
  if (p === 'P1') return 'warning'
  return 'info'
}

function goProjectCenter() {
  router.push({ name: 'ProjectCenterList' })
}

// === 拉取列表 ===
async function refreshList() {
  if (!currentProjectId.value) {
    flows.value = []
    return
  }
  loading.value = true
  try {
    const r = await automationFlowApi.list(currentProjectId.value)
    if (r.ok) {
      flows.value = Array.isArray(r.data) ? r.data : []
    } else {
      ElMessage.error(r.message || '加载编排失败')
    }
  } catch (e) {
    ElMessage.error(e.message || '加载编排失败')
  } finally {
    loading.value = false
  }
}

watch(
  () => projectStore.currentProjectId,
  (newId, oldId) => {
    if (newId === oldId) return
    if (newId) {
      viewMode.value = 'list'
      refreshList()
    } else {
      flows.value = []
      viewMode.value = 'list'
    }
  },
)

onMounted(() => {
  if (currentProjectId.value) refreshList()
})

// === 新增 → 切编辑视图 ===
function openCreateDialog() {
  createForm.name = ''
  createForm.description = ''
  createVisible.value = true
  setTimeout(() => createFormRef.value?.clearValidate(), 50)
}
function onCreateDialogClosed() {
  createFormRef.value?.resetFields()
}

function _buildInitialEditing({ id, name, description, priority, case_flows = null }) {
  return {
    id,
    name: name || '',
    description: description || '',
    priority: priority || 'medium',
    tags: [],
    case_flows: Array.isArray(case_flows) && case_flows.length
      ? case_flows
      : [{
          id,
          title: name || '未命名编排',
          priority: 'medium',
          tags: [],
          tasks: [],
        }],
  }
}

async function onCreateSubmit() {
  try {
    await createFormRef.value.validate()
  } catch { return }
  creating.value = true
  try {
    const r = await automationFlowApi.create(currentProjectId.value, {
      name: createForm.name.trim(),
      description: (createForm.description || '').trim(),
    })
    if (!r.ok) {
      ElMessage.error(r.message || '创建失败')
      return
    }
    ElMessage.success('已创建，进入编辑视图')
    createVisible.value = false
    selectedNodeIdx.value = 0
    editing.value = _buildInitialEditing({
      id: r.data.id,
      name: r.data.name,
      description: r.data.description,
    })
    Object.assign(editForm, {
      name: editing.value.name,
      description: editing.value.description,
    })
    viewMode.value = 'edit'
    refreshList()
  } catch (e) {
    ElMessage.error(e.message || '创建失败')
  } finally {
    creating.value = false
  }
}

// === 复制 / 删除 / 查看 / 编辑入口（与 V3 一致）===
async function onDuplicate(row) {
  if (!row?.id) return
  duplicatingId.value = row.id
  try {
    const r = await automationFlowApi.duplicate(currentProjectId.value, row.id)
    if (!r.ok) {
      ElMessage.error(r.message || '复制失败')
      return
    }
    ElMessage.success(`已复制为「${r.data.name}」`)
    refreshList()
  } catch (e) {
    ElMessage.error(e.message || '复制失败')
  } finally {
    duplicatingId.value = ''
  }
}

async function onDelete(row) {
  if (!row?.id) return
  try {
    await ElMessageBox.confirm(
      `确定要删除编排「${row.name || row.id}」吗？对应的 yaml 文件会被永久删除。`,
      '删除编排',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' },
    )
  } catch { return }
  try {
    const r = await automationFlowApi.remove(currentProjectId.value, row.id)
    if (!r.ok) {
      ElMessage.error(r.message || '删除失败')
      return
    }
    ElMessage.success('已删除')
    refreshList()
  } catch (e) {
    ElMessage.error(e.message || '删除失败')
  }
}

async function onView(row) {
  if (!row?.id) return
  detailVisible.value = true
  detailLoading.value = true
  try {
    const r = await automationFlowApi.detail(currentProjectId.value, row.id)
    if (!r.ok) {
      ElMessage.error(r.message || '读取失败')
      detail.value = null
      detailVisible.value = false
      return
    }
    detail.value = r.data
  } catch (e) {
    ElMessage.error(e.message || '读取失败')
    detail.value = null
    detailVisible.value = false
  } finally {
    detailLoading.value = false
  }
}

async function onEdit(row) {
  if (!row?.id) return
  editLoading.value = true
  try {
    const r = await automationFlowApi.detail(currentProjectId.value, row.id)
    if (!r.ok) {
      ElMessage.error(r.message || '读取失败')
      return
    }
    editing.value = _buildInitialEditing({
      id: r.data.id,
      name: r.data.name,
      description: r.data.description,
      priority: r.data.priority,
      case_flows: r.data.case_flows || [],
    })
    Object.assign(editForm, {
      name: r.data.name || '',
      description: r.data.description || '',
      priority: r.data.priority || 'medium',
    })
    setTimeout(() => {
      viewMode.value = 'edit'
      selectedNodeIdx.value = 0
      editLoading.value = false
      setTimeout(() => editFormRef.value?.clearValidate(), 60)
    }, 0)
  } catch (e) {
    editLoading.value = false
    ElMessage.error(e.message || '读取失败')
  }
}

// === 保存编辑视图 ===
async function onSave() {
  if (!editing.value) return
  try {
    await editFormRef.value.validate()
  } catch { return }
  saving.value = true
  try {
    if (editing.value.case_flows?.[0]) {
      editing.value.case_flows[0].title = editForm.name.trim() || '未命名编排'
      editing.value.case_flows[0].id = editing.value.id
      editing.value.case_flows[0].priority = editForm.priority || 'medium'
    }
    const body = {
      name: (editForm.name || '').trim(),
      description: (editForm.description || '').trim(),
      case_flows: editing.value.case_flows || [],
    }
    const r = await automationFlowApi.update(currentProjectId.value, editing.value.id, body)
    if (!r.ok) {
      ElMessage.error(r.message || '保存失败')
      return
    }
    if (!r.data) throw new Error('保存响应缺少 data 字段')
    ElMessage.success(`已保存「${r.data.name || '未命名编排'}」`)
    editing.value = _buildInitialEditing({
      id: r.data.id,
      name: r.data.name || '',
      description: r.data.description || '',
      case_flows: editing.value.case_flows,
    })
    await refreshList()
    viewMode.value = 'list'
    editing.value = null
  } catch (e) {
    ElMessage.error(e.message || '保存失败')
  } finally {
    saving.value = false
  }
}

function onEditCancel() {
  editing.value = null
  editFormRef.value?.resetFields()
  viewMode.value = 'list'
}

// === 节点级操作：上移 / 下移 / 删除（选中态随之同步）===
function onNodeMove(idx, dir) {
  const j = idx + dir
  if (j < 0 || j >= tasks.value.length) return
  const cf = editing.value.case_flows[0]
  if (!cf || !Array.isArray(cf.tasks)) return
  const tmp = cf.tasks[idx]
  cf.tasks[idx] = cf.tasks[j]
  cf.tasks[j] = tmp
  if (selectedNodeIdx.value === idx) selectedNodeIdx.value = j
  else if (selectedNodeIdx.value === j) selectedNodeIdx.value = idx
}

async function onNodeDelete(idx) {
  const node = tasks.value[idx]
  if (!node) return
  try {
    await ElMessageBox.confirm(
      `确定要删除「${node.title || node.source_id}」吗？删除后无法恢复。`,
      '删除节点',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' },
    )
  } catch { return }
  const cf = editing.value.case_flows?.[0]
  if (!cf || !Array.isArray(cf.tasks)) return
  cf.tasks.splice(idx, 1)
  if (idx < selectedNodeIdx.value) selectedNodeIdx.value -= 1
  else clampSelection()
  ElMessage.success('已删除节点')
}

// === 添加节点弹窗 ===
async function openNodeAddDialog() {
  if (!currentProjectId.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  // 重置本弹窗全部状态
  nodeAddType.value = 'function'
  fnAddSelectedType.value = ''
  fnAddKeyword.value = ''
  fnAddPage.value = 1
  fnAddChecked.value = []
  caseAddSelectedType.value = ''
  caseAddKeyword.value = ''
  caseAddPage.value = 1
  caseAddChecked.value = []
  nodeAddVisible.value = true
  // 加载默认（function）数据
  await loadNodeAddData()
}

async function loadNodeAddData() {
  if (!currentProjectId.value) return
  nodeAddLoading.value = true
  try {
    if (nodeAddType.value === 'function') {
      const [tRes, fRes] = await Promise.all([
        funcTypeApi.list(currentProjectId.value),
        functionApi.list(currentProjectId.value, { includeDisabled: true }),
      ])
      fnTypes.value = tRes.ok ? (tRes.data || []) : []
      fnAll.value = fRes.ok ? (fRes.data || []) : []
      await nextTick()
      fnAddTableRef.value?.clearSelection?.()
    } else {
      // testcase
      const tRes = await testcaseApi.listTypes(currentProjectId.value)
      if (!tRes.ok) {
        // 后端返回 BizException（目录不存在等）→ 友好提示
        ElMessage.error(tRes.message || '读取测试用例类型失败')
        caseTypes.value = []
        caseAll.value = []
        return
      }
      caseTypes.value = tRes.data || []
      caseAll.value = []
      // 预加载第一个类型
      if (caseTypes.value.length) {
        caseAddSelectedType.value = caseTypes.value[0].name
        await loadCasesForType(caseTypes.value[0].name)
      } else {
        caseAddSelectedType.value = ''
      }
    }
  } catch (e) {
    ElMessage.error(e.message || '加载节点数据失败')
  } finally {
    nodeAddLoading.value = false
  }
}

async function onNodeAddTypeChange() {
  fnAddChecked.value = []
  caseAddChecked.value = []
  await loadNodeAddData()
}

async function loadCasesForType(typeName) {
  const r = await testcaseApi.list(currentProjectId.value, typeName)
  if (!r.ok) {
    ElMessage.error(r.message || '读取测试用例失败')
    caseAll.value = []
    return
  }
  caseAll.value = r.data || []
  await nextTick()
  caseAddTableRef.value?.clearSelection?.()
}

watch(caseAddSelectedType, async (t) => {
  if (!nodeAddVisible.value) return
  if (nodeAddType.value !== 'testcase') return
  if (!t) {
    caseAll.value = []
    return
  }
  caseAddPage.value = 1
  caseAddChecked.value = []
  await loadCasesForType(t)
})

function onNodeAddDialogClosed() {
  fnAddSelectedType.value = ''
  fnAddKeyword.value = ''
  fnAddPage.value = 1
  fnAddChecked.value = []
  caseAddSelectedType.value = ''
  caseAddKeyword.value = ''
  caseAddPage.value = 1
  caseAddChecked.value = []
}

function onFnAddSelectionChange(rows) { fnAddChecked.value = rows || [] }
function onCaseAddSelectionChange(rows) { caseAddChecked.value = rows || [] }

const pickedCount = computed(() =>
  nodeAddType.value === 'function' ? fnAddChecked.value.length : caseAddChecked.value.length
)
const canConfirmAdd = computed(() => pickedCount.value > 0)

// 选中函数 / 用例 → 转成 case_flow task 节点
function buildFunctionTask(fn) {
  return {
    title: fn.name || fn.code,
    type: 'dynamic-function',
    source_id: fn.code,
    input_datas: [],
    output_datas: (fn.outputs || []).map(o => ({
      name: o.name || o.code || '',
      value: o.code || '',
    })),
  }
}

function buildCaseTask(c) {
  return {
    title: c.case_title || c.case_id,
    type: c.case_type,           // 来自用例 yaml 的 case_type（web / app / ...）
    case_type: c.case_type,       // 冗余存一份方便编辑器直接拿
    source_id: c.case_id,         // 测试用例的 UUID
    input_datas: [],
    output_datas: [],
  }
}

function onNodeAddConfirm() {
  if (!editing.value) {
    nodeAddVisible.value = false
    return
  }
  if (!pickedCount.value) {
    nodeAddVisible.value = false
    return
  }
  // 确保 case_flows[0] 存在
  if (!editing.value.case_flows || editing.value.case_flows.length === 0) {
    editing.value.case_flows = [{
      id: editing.value.id,
      title: editing.value.name || '未命名编排',
      priority: editing.value.priority || 'medium',
      tags: [],
      tasks: [],
    }]
  }
  const cf = editing.value.case_flows[0]
  if (!Array.isArray(cf.tasks)) cf.tasks = []
  const newTasks = nodeAddType.value === 'function'
    ? fnAddChecked.value.map(buildFunctionTask)
    : caseAddChecked.value.map(buildCaseTask)
  cf.tasks.push(...newTasks)
  selectedNodeIdx.value = cf.tasks.length - newTasks.length   // 选中第一个新加的节点
  ElMessage.success(`已添加 ${newTasks.length} 个节点`)
  nodeAddVisible.value = false
}
</script>

<style scoped>
/* 操作列：与 MCP 中心一致（左对齐小号按钮组） */
.row-actions {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
}

.af-page {
  display: flex; flex-direction: column;
  /* 高度由布局层 .tab-page-view（flex）分配，不再用 100vh 魔法数（避免进入页面就出滚动条） */
  flex: 1;
  min-height: 0;
  padding: 12px 16px 16px;
  box-sizing: border-box;
}

.id-mono {
  font-family: var(--font-mono);
  color: var(--color-primary);
  word-break: break-all;
}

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
.right-actions { display: flex; align-items: center; gap: 8px; margin-left: auto; }

.table-card {
  flex: 1; min-height: 0;
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  padding: 16px;
  display: flex; flex-direction: column;
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}
.empty-tip { padding: 60px 0; text-align: center; }

/* 名称单行显示：超长省略号（show-overflow-tooltip 悬停看全名） */
.name-cell { display: flex; align-items: center; gap: 8px; min-width: 0; }
.name-icon { color: var(--color-primary); flex-shrink: 0; }
.name-text {
  font-weight: 500;
  color: var(--color-text);
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.desc-text {
  color: var(--color-text-2);
  font-size: 13px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  display: inline-block;
  max-width: 360px;
}
.tag-item { margin-right: 4px; }
.mono { font-family: var(--font-mono); font-size: 12px; color: var(--color-text-2); }

.detail-body { display: flex; flex-direction: column; gap: 12px; }
.hint {
  display: flex; align-items: center; gap: 6px;
  font-size: 12px; color: var(--color-text-3);
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  background: rgba(0, 212, 255, 0.05);
  border: 1px dashed var(--color-border);
}

/* ======== 编辑视图 ======== */
.edit-page {
  display: flex; flex-direction: column;
  flex: 1; min-height: 0;
  gap: 12px; margin-top: 0;
}
.edit-card {
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  padding: 14px 18px;
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}
.edit-card-header {
  display: flex; align-items: center; gap: 8px;
  font-size: 14px; font-weight: 600;
  color: var(--color-text);
  padding-bottom: 8px;
  margin-bottom: 10px;
  border-bottom: 1px solid var(--color-border);
}
.edit-card-header .el-icon { color: var(--color-primary); }
.edit-card-header .grow { flex: 1; }
.edit-form { width: 100%; }

/* 基础信息折叠 */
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

/* 基础信息紧凑布局：名称/等级/ID 一行 + 说明 */
.edit-form.compact .el-form-item { margin-bottom: 12px; }
.edit-form.compact .el-form-item:last-child { margin-bottom: 0; }
.edit-form .form-row {
  display: flex; align-items: flex-start; gap: 16px;
}
.edit-form .fi-name { flex: 1; min-width: 0; }
.edit-form .fi-priority { width: 150px; flex-shrink: 0; }
.edit-form .priority-select { width: 100%; }
.edit-form .fi-id { margin-left: auto; max-width: 38%; }
.edit-form .fi-id .id-mono {
  font-size: 12px;
  line-height: 32px;
}

.nodes-placeholder { padding: 16px 0 8px; }

/* 节点区：flex 撑满剩余高度 */
.nodes-card {
  flex: 1; min-height: 0;
  display: flex; flex-direction: column;
}
.nodes-card .edit-card-header { flex-shrink: 0; }
.nodes-card .nodes-placeholder { flex: 1; display: flex; align-items: center; justify-content: center; }

/* ======== 节点 master-detail ======== */
.node-master-detail {
  flex: 1; min-height: 0;
  display: flex;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  overflow: hidden;
}

/* 左：基础信息列表 */
.node-side {
  width: 300px; flex-shrink: 0;
  border-right: 1px solid var(--color-border);
  background: rgba(15, 23, 42, 0.35);
  overflow: auto;
  padding: 10px;
  display: flex; flex-direction: column; gap: 8px;
}
html[data-theme="light"] .node-side { background: rgba(248, 250, 252, 0.8); }

.node-side-item {
  border: 1px solid var(--color-border);
  border-left-width: 3px;
  border-radius: var(--radius-sm);
  padding: 9px 11px;
  cursor: pointer;
  background: var(--bg-surface);
  transition: border-color 150ms, background 150ms;
  flex-shrink: 0;
}
.node-side-item.node-card-fn   { border-left-color: rgba(0, 212, 255, 0.6); }
.node-side-item.node-card-case { border-left-color: rgba(16, 185, 129, 0.6); }
.node-side-item:hover { border-color: rgba(0, 212, 255, 0.45); }
.node-side-item.active {
  border-color: var(--color-primary);
  background: rgba(0, 212, 255, 0.10);
}
.node-side-item .grow { flex: 1; }

.node-side-item .side-item-top {
  display: flex; align-items: center; gap: 7px;
  margin-bottom: 5px;
}
.node-side-item .side-idx {
  width: 20px; height: 20px;
  display: flex; align-items: center; justify-content: center;
  background: var(--color-primary);
  color: #020617;
  border-radius: 50%;
  font-size: 11px; font-weight: 700;
  flex-shrink: 0;
}
.node-side-item.node-card-case .side-idx { background: var(--color-accent, #10b981); }
.node-side-item .side-ops { display: flex; flex-shrink: 0; }
.node-side-item .side-ops .el-button { margin-left: 0; }
.node-side-item .side-title {
  font-size: 13px; font-weight: 600;
  color: var(--color-text);
  word-break: break-all;
  line-height: 1.4;
}
.node-side-item .side-source {
  margin-top: 4px;
  font-size: 11px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.node-side-item .side-source code {
  font-family: var(--font-mono);
  color: var(--color-text-3);
}

/* 右：编辑面板（内部自滚动，代码块占满剩余空间）*/
.node-detail {
  flex: 1; min-width: 0;
  display: flex; flex-direction: column;
  overflow: hidden;
  padding: 14px 16px;
}

/* ======== 添加节点弹窗 ======== */
.node-type-picker {
  display: flex; align-items: center; gap: 12px;
  margin-bottom: 12px;
  padding: 0 4px;
}
.node-type-picker .grow { flex: 1; }
.node-type-picker .type-tip {
  font-size: 12px; color: var(--color-text-3);
}
.node-type-picker .type-tip code {
  font-family: var(--font-mono);
  background: rgba(0, 212, 255, 0.06);
  padding: 1px 6px;
  border-radius: 3px;
  color: var(--color-primary);
}

.node-add-layout {
  display: flex;
  height: 60vh;
  gap: 0;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  overflow: hidden;
}
.node-add-side {
  width: 220px;
  flex-shrink: 0;
  background: rgba(15, 23, 42, 0.4);
  border-right: 1px solid var(--color-border);
  display: flex; flex-direction: column;
}
html[data-theme="light"] .node-add-side { background: rgba(248, 250, 252, 0.8); }
.node-add-side .side-header {
  padding: 12px 14px;
  font-weight: 600;
  font-size: 13px;
  display: flex; align-items: center; gap: 6px;
  border-bottom: 1px solid var(--color-border);
  color: var(--color-text);
}
.node-add-side .type-tree {
  list-style: none; margin: 0; padding: 6px;
  flex: 1; overflow: auto;
}
.node-add-side .type-item {
  display: flex; align-items: center; gap: 6px;
  padding: 7px 10px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  font-size: 13px;
  color: var(--color-text-2);
  transition: var(--transition, 200ms);
  user-select: none;
}
.node-add-side .type-item:hover {
  background: rgba(0, 212, 255, 0.08);
  color: var(--color-text);
}
.node-add-side .type-item.active {
  background: rgba(0, 212, 255, 0.18);
  color: var(--color-primary);
  font-weight: 600;
}
.node-add-side .ml-auto { margin-left: auto; }
.node-add-side .type-empty {
  padding: 14px; font-size: 12px;
  color: var(--color-text-3); text-align: center;
}

.node-add-main {
  flex: 1; min-width: 0;
  display: flex; flex-direction: column;
  padding: 12px;
  gap: 10px;
}
.node-add-main .main-header {
  display: flex; align-items: center; gap: 12px;
}
.node-add-main .search-input { width: 260px; }
.node-add-main .grow { flex: 1; }
.node-add-main .count-tip {
  font-size: 12px; color: var(--color-text-3);
}
.node-add-main .pager-bar {
  display: flex; justify-content: flex-end;
  padding: 6px 0 0;
}

.code-cell {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--color-primary);
  background: rgba(0, 212, 255, 0.06);
  padding: 1px 6px;
  border-radius: 3px;
}
.io-counts {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--color-text-2);
}
.case-title-cell {
  font-weight: 500;
  color: var(--color-text);
  word-break: break-all;
}

:deep(.el-dialog__body) { padding-top: 16px; padding-bottom: 12px; }
</style>
