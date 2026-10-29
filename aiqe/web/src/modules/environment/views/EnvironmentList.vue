<template>
  <div class="page-container">
    <!-- 操作栏：标题 + 数量 + 「!」悬停提示（左） / 按钮组（右），底部细分割线 -->
    <div class="page-action-bar">
      <div class="page-title-area">
        <h1 class="page-title">
          AI-测试环境
          <span v-if="currentProject" class="count">共 {{ envList.length }} 个环境</span>
          <el-tooltip placement="bottom" effect="dark" popper-class="action-hint-popper">
            <template #content>
              <span v-if="currentProject">
                当前项目 {{ currentProject.name }}，文件落盘到 <code>AI-测试环境/{环境名称}</code>，Key 仅允许英文字母
              </span>
              <span v-else>请先在左侧选择项目，再配置测试环境</span>
            </template>
            <el-icon class="hint-icon"><InfoFilled /></el-icon>
          </el-tooltip>
        </h1>
      </div>
      <div class="right-actions">
        <el-button :icon="Refresh" :loading="loading" @click="refresh" :disabled="!currentProjectId">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreateDialog" :disabled="!currentProjectId">新增环境</el-button>
      </div>
    </div>

    <el-empty v-if="!loading && currentProjectId && envList.length === 0" description="该项目还没有环境，点击右上角「新增环境」创建" />

    <!-- 卡片网格：布局与 Skill 中心一致 -->
    <div v-else-if="currentProjectId" v-loading="loading" class="env-body">
      <div class="env-grid">
        <article
          v-for="env in envList"
          :key="env.key"
          class="env-card"
          :class="{ 'is-default': env.isDefault, 'is-disabled': !env.enabled }"
        >
          <div class="card-head">
            <div class="card-icon">
              <el-icon><Cpu /></el-icon>
            </div>
            <h3 class="card-title" :title="env.name">{{ env.name }}</h3>
            <el-tag v-if="env.isDefault" type="warning" size="small" effect="plain">默认</el-tag>
            <el-tag v-if="!env.enabled" type="info" size="small" effect="plain">已禁用</el-tag>
          </div>

          <p class="card-desc">{{ env.description || '（无说明）' }}</p>

          <div class="card-footer">
            <div class="meta-info">
              <div class="meta-row">
                <el-icon class="meta-icon"><Key /></el-icon>
                <span class="key-text">{{ env.key }}</span>
              </div>
              <div class="meta-row">
                <el-icon class="meta-icon"><DataLine /></el-icon>
                <span>{{ env.varCount }} 个变量</span>
              </div>
              <div class="meta-row">
                <el-icon class="meta-icon"><Clock /></el-icon>
                <span>{{ formatTime(env.updatedAt) }}</span>
              </div>
            </div>
            <div class="actions">
              <button class="action-btn" title="环境变量配置" aria-label="环境变量配置" @click="openVarDialog(env)">
                <el-icon><Setting /></el-icon>
              </button>
              <button class="action-btn" title="设为默认" aria-label="设为默认" :disabled="env.isDefault" @click="onSetDefault(env)">
                <el-icon><Star /></el-icon>
              </button>
              <button
                class="action-btn"
                :title="env.enabled ? '禁用' : '启用'"
                :aria-label="env.enabled ? '禁用' : '启用'"
                :disabled="env.isDefault"
                @click="onToggle(env)"
              >
                <el-icon><CircleClose v-if="env.enabled" /><CircleCheck v-else /></el-icon>
              </button>
              <button class="action-btn danger" title="删除" aria-label="删除" :disabled="env.isDefault" @click="onDelete(env)">
                <el-icon><Delete /></el-icon>
              </button>
            </div>
          </div>
        </article>
      </div>
    </div>
  </div>

  <!-- 新增环境 弹窗 -->
  <el-dialog v-model="createOpen" title="新增测试环境" width="480px" :close-on-click-modal="false">
    <el-form ref="createFormRef" :model="createForm" :rules="createRules" label-width="84px">
      <el-form-item label="环境标识" prop="key">
        <el-input v-model="createForm.key" placeholder="例如 staging / prod" />
        <div class="form-hint">仅允许英文字母，将作为文件名（唯一）</div>
      </el-form-item>
      <el-form-item label="环境名称" prop="name">
        <el-input v-model="createForm.name" placeholder="例如：预发布环境" />
      </el-form-item>
      <el-form-item label="用途说明" prop="description">
        <el-input
          v-model="createForm.description"
          type="textarea"
          :rows="3"
          placeholder="描述该环境的用途，方便团队成员识别"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="createOpen = false">取消</el-button>
      <el-button type="primary" :loading="creating" @click="onCreate">创建</el-button>
    </template>
  </el-dialog>

  <EnvVarDialog
    v-if="varDialogOpen"
    v-model="varDialogOpen"
    :project-id="currentProjectId"
    :env="currentEnv"
    @updated="refresh"
  />
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { storeToRefs } from 'pinia'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { envApi } from '../../../api/environment.js'
import EnvVarDialog from '../../../components/dialogs/EnvVarDialog.vue'
import {
  InfoFilled, Plus, Refresh,
  Cpu, Setting, Star, Delete, Key, DataLine, Clock, CircleClose, CircleCheck,
} from '@element-plus/icons-vue'

const projectStore = useCurrentProjectStore()
const { projects, currentProject } = storeToRefs(projectStore)
const currentProjectId = computed(() => projectStore.currentProjectId || '')

watch(
  () => projectStore.currentProjectId,
  (v) => { if (v) refresh() }
)

const envList = ref([])
const loading = ref(false)

async function refresh() {
  if (!currentProjectId.value) {
    envList.value = []
    return
  }
  loading.value = true
  try {
    const r = await envApi.list(currentProjectId.value)
    if (r.ok) envList.value = r.data
    else { envList.value = []; ElMessage.error(r.message || '加载失败') }
  } finally {
    loading.value = false
  }
}

const createOpen = ref(false)
const creating = ref(false)
const createFormRef = ref()
const createForm = reactive({ key: '', name: '', description: '' })
const createRules = {
  key: [
    { required: true, message: '请输入环境 Key', trigger: 'blur' },
    { pattern: /^[A-Za-z]+$/, message: '仅允许英文字母', trigger: 'blur' },
  ],
  name: [{ required: true, message: '请输入环境名称', trigger: 'blur' }],
}

function openCreateDialog() {
  if (!currentProjectId.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  Object.assign(createForm, { key: '', name: '', description: '' })
  createOpen.value = true
}

async function onCreate() {
  await createFormRef.value.validate()
  creating.value = true
  try {
    const r = await envApi.create(currentProjectId.value, { ...createForm })
    if (r.ok) {
      ElMessage.success('创建成功')
      createOpen.value = false
      refresh()
    } else {
      ElMessage.error(r.message || '创建失败')
    }
  } finally {
    creating.value = false
  }
}

async function onSetDefault(env) {
  const r = await envApi.setDefault(currentProjectId.value, env.key)
  if (r.ok) { ElMessage.success(`已将「${env.name}」设为默认环境`); refresh() }
  else ElMessage.error(r.message)
}

async function onToggle(env) {
  const r = await envApi.toggle(currentProjectId.value, env.key)
  if (r.ok) { ElMessage.success(r.message); refresh() }
  else ElMessage.error(r.message)
}

async function onDelete(env) {
  try {
    await ElMessageBox.confirm(
      `确认删除环境「${env.name}」？该环境的目录及 env_var.yaml 都会被移除。`,
      '删除确认',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch { return }
  const r = await envApi.remove(currentProjectId.value, env.key)
  if (r.ok) { ElMessage.success('删除成功'); refresh() }
  else ElMessage.error(r.message)
}

const varDialogOpen = ref(false)
const currentEnv = ref(null)
function openVarDialog(env) {
  currentEnv.value = env
  varDialogOpen.value = true
}

function formatTime(ms) {
  if (!ms) return '-'
  const d = new Date(ms)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

onMounted(refresh)
</script>

<style scoped>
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
.right-actions { display: flex; gap: 8px; margin-left: auto; }

/* ================= 卡片网格（与 Skill 中心一致） ================= */
.env-body { min-height: 160px; }

.env-grid {
  display: grid;
  /* 最小 320px，剩余空间平分 */
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 20px;
  padding-bottom: 40px;
}

.env-card {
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
.env-card:hover {
  border-color: var(--color-border-glow);
  box-shadow: var(--shadow);
  transform: translateY(-2px);
}
.env-card.is-default { border-color: rgba(251, 191, 36, 0.4); }
.env-card.is-disabled { opacity: 0.55; }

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
  align-items: center;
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
}
.meta-icon { font-size: 12px; flex-shrink: 0; }
.key-text {
  color: var(--color-primary);
  background: rgba(0, 212, 255, 0.08);
  padding: 1px 6px;
  border-radius: 3px;
  font-family: var(--font-mono);
  font-size: 12px;
}

/* 极简图标操作按钮 */
.actions {
  display: flex;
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
.action-btn.danger:hover {
  background: rgba(244, 63, 94, 0.12);
  border-color: rgba(244, 63, 94, 0.35);
  color: var(--color-danger);
}

.form-hint { font-size: 12px; color: var(--color-text-3); margin-top: 2px; line-height: 1.5; }
/* 页头说明已并入 page-action-bar 的 action-hint（含行内 code 样式） */
</style>
