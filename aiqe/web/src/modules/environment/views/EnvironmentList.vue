<template>
  <div class="page-container">
    <div class="page-header">
      <h1>AI-测试环境</h1>
      <div class="header-meta">
        <el-icon><InfoFilled /></el-icon>
        <span class="meta-text">
          环境以【默认】的为核心，文件落盘到 <code>AI-测试环境/{环境名称}</code>
        </span>
      </div>
    </div>

    <div class="toolbar-row">
      <div class="left-tip">
        <el-icon><InfoFilled /></el-icon>
        <span v-if="currentProject">
          当前项目 <b>{{ currentProject.name }}</b>，共 {{ envList.length }} 个环境。Key 仅允许英文字母。
        </span>
        <span v-else>请先在左侧选择项目，再配置测试环境。</span>
      </div>
      <div class="right-actions">
        <el-button :icon="Refresh" :loading="loading" @click="refresh" :disabled="!currentProjectId">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreateDialog" :disabled="!currentProjectId">新增环境</el-button>
      </div>
    </div>

    <el-empty v-if="!loading && currentProjectId && envList.length === 0" description="该项目还没有环境，点击右上角「新增环境」创建" />

    <el-row v-else-if="currentProjectId" :gutter="16" v-loading="loading">
      <el-col v-for="env in envList" :key="env.key" :span="8" style="margin-bottom: 16px;">
        <div
          class="env-card"
          :class="{ 'is-default': env.isDefault, 'is-disabled': !env.enabled }"
        >
          <div class="card-header">
            <div class="title-row">
              <el-icon class="env-icon"><Cpu /></el-icon>
              <span class="title" :title="env.name">{{ env.name }}</span>
              <el-tag v-if="env.isDefault" type="warning" size="small" effect="dark">默认</el-tag>
              <el-tag v-if="!env.enabled" type="info" size="small">已禁用</el-tag>
            </div>
            <el-dropdown @command="(c) => onCmd(c, env)" @click.stop>
              <el-button text :icon="MoreFilled" size="small" />
              <template #dropdown>
                <el-dropdown-item command="vars" :icon="Setting">环境变量配置</el-dropdown-item>
                <el-dropdown-item command="setDefault" :icon="Star" :disabled="env.isDefault">设为默认</el-dropdown-item>
                <el-dropdown-item command="toggle" :icon="env.enabled ? 'CircleClose' : 'CircleCheck'" :disabled="env.isDefault">
                  {{ env.enabled ? '禁用' : '启用' }}
                </el-dropdown-item>
                <el-dropdown-item command="delete" :icon="Delete" :disabled="env.isDefault" divided>删除</el-dropdown-item>
              </template>
            </el-dropdown>
          </div>

          <div class="description">{{ env.description || '（无说明）' }}</div>

          <div class="meta-row">
            <div class="meta-item">
              <el-icon><Key /></el-icon>
              <span class="key-text">{{ env.key }}</span>
            </div>
            <div class="meta-item">
              <el-icon><DataLine /></el-icon>
              <span>{{ env.varCount }} 个变量</span>
            </div>
          </div>
          <div class="meta-row meta-sub">
            <el-icon><Clock /></el-icon>
            <span>{{ formatTime(env.updatedAt) }}</span>
          </div>

          <div class="card-footer">
            <el-button size="small" type="primary" plain :icon="Setting" @click="openVarDialog(env)" style="width: 100%">
              环境变量配置
            </el-button>
          </div>
        </div>
      </el-col>
    </el-row>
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
  InfoFilled, Plus, Refresh, MoreFilled,
  Cpu, Setting, Star, Delete, Key, DataLine, Clock,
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

function onCmd(cmd, env) {
  if (cmd === 'vars') return openVarDialog(env)
  if (cmd === 'setDefault') return onSetDefault(env)
  if (cmd === 'toggle') return onToggle(env)
  if (cmd === 'delete') return onDelete(env)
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
.toolbar-row {
  display: flex; align-items: center; justify-content: space-between;
  margin-bottom: 16px;
}
.left-tip {
  color: var(--color-text-3);
  font-size: 13px;
  display: flex; align-items: center; gap: 6px;
}
.left-tip b { color: var(--color-text); font-weight: 600; }
.right-actions { display: flex; gap: 8px; }

.env-card {
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  padding: 18px;
  transition: var(--transition);
  position: relative;
  overflow: hidden;
  height: 100%;
  display: flex;
  flex-direction: column;
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}
.env-card:hover {
  border-color: var(--color-border-glow);
  transform: translateY(-2px);
  box-shadow: var(--shadow), 0 0 20px rgba(0, 212, 255, 0.15);
}
.env-card.is-default {
  border-color: rgba(251, 191, 36, 0.4);
}
.env-card.is-disabled {
  opacity: 0.55;
}

.card-header {
  display: flex; align-items: flex-start; justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}
.title-row {
  display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0;
}
.env-icon {
  color: var(--color-primary);
  font-size: 18px;
  flex-shrink: 0;
}
.title {
  font-size: 15px; font-weight: 600; color: var(--color-text);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

.description {
  color: var(--color-text-2);
  font-size: 13px;
  line-height: 1.6;
  margin-bottom: 12px;
  min-height: 40px;
  display: -webkit-box;
  -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}

.meta-row {
  display: flex; align-items: center; gap: 14px;
  color: var(--color-text-3);
  font-size: 12px;
  font-family: var(--font-mono);
  margin-bottom: 4px;
}
.meta-row.meta-sub { margin-bottom: 12px; }
.meta-item { display: flex; align-items: center; gap: 4px; }
.key-text {
  color: var(--color-primary);
  background: rgba(0, 212, 255, 0.08);
  padding: 1px 6px;
  border-radius: 3px;
  font-size: 12px;
}

.card-footer { margin-top: auto; padding-top: 8px; }

.form-hint { font-size: 12px; color: var(--color-text-3); margin-top: 2px; line-height: 1.5; }
.header-meta {
  display: flex; align-items: center; gap: 8px;
  color: var(--color-text-3);
  font-size: 13px;
}
.header-meta code {
  background: var(--bg-elev-2);
  padding: 1px 6px;
  border-radius: 3px;
  color: var(--color-primary);
  font-size: 12px;
}
.meta-text { font-size: 12px; color: var(--color-text-3); }
</style>
