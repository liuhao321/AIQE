<template>
  <div class="page-container">
    <div class="page-header">
      <h1>项目中心</h1>
    </div>

    <div class="toolbar-row">
      <div class="left-tip">
        <el-icon><InfoFilled /></el-icon>
        <span>共 {{ projects.length }} 个项目。点击卡片可切换为"当前项目"，跳转到文件管理。</span>
      </div>
      <el-button type="primary" :icon="Plus" @click="openCreate">新建项目</el-button>
    </div>

    <el-empty v-if="!loading && projects.length === 0" description="暂无项目，点击右上角新建" />

    <el-row v-else :gutter="16" v-loading="loading">
      <el-col v-for="p in projects" :key="p.id" :span="8" style="margin-bottom: 16px;">
        <div
          class="project-card"
          :class="{ 'is-current': currentId === p.id, 'is-default': p.isDefault }"
          @click="onSelect(p)"
        >
          <div class="card-header">
            <div class="title-row">
              <el-icon class="folder-icon"><Folder /></el-icon>
              <span class="title">{{ p.name }}</span>
              <el-tag v-if="p.isDefault" type="warning" size="small" effect="dark">默认</el-tag>
              <el-tag v-if="currentId === p.id" type="success" size="small" effect="dark">当前</el-tag>
            </div>
            <el-dropdown @command="(c) => onCmd(c, p)" @click.stop>
              <el-button text :icon="MoreFilled" @click.stop size="small" />
              <template #dropdown>
                <el-dropdown-item command="edit" :disabled="p.isDefault">编辑</el-dropdown-item>
                <el-dropdown-item command="delete" :disabled="p.isDefault" divided>删除</el-dropdown-item>
              </template>
            </el-dropdown>
          </div>

          <div class="description">{{ p.description || '（无描述）' }}</div>

          <div class="workspace">
            <el-icon><FolderOpened /></el-icon>
            <span class="path">{{ p.workspacePath || '默认目录' }}</span>
          </div>
        </div>
      </el-col>
    </el-row>
  </div>

  <!-- 新建 / 编辑弹窗 -->
  <el-dialog
    v-model="dialogVisible"
    :title="editing ? '编辑项目' : '新建项目'"
    width="520px"
    :close-on-click-modal="false"
    @closed="onDialogClosed"
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="100px" label-position="top">
      <el-form-item label="项目名称" prop="name" required>
        <el-input v-model="form.name" placeholder="例如：电商平台测试" maxlength="100" show-word-limit />
      </el-form-item>
      <el-form-item label="工作空间目录" prop="workspace_path">
        <el-input v-model="form.workspace_path" :placeholder="workspacePlaceholder" maxlength="500" />
        <div class="form-tip">
          不填则使用默认目录 <code>{{ workspaceHint }}</code>
        </div>
      </el-form-item>
      <el-form-item label="项目描述" prop="description">
        <el-input v-model="form.description" type="textarea" :rows="3" placeholder="可选" maxlength="500" show-word-limit />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="dialogVisible = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="onSubmit">保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, onMounted, computed, reactive } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { InfoFilled, Plus, MoreFilled, Folder, FolderOpened } from '@element-plus/icons-vue'
import { projectApi } from '../../../api/project.js'
import { workspaceApi } from '../../../api/workspace.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'

const router = useRouter()
const currentStore = useCurrentProjectStore()
const projects = computed(() => currentStore.projects)
const currentId = computed(() => currentStore.currentProjectId)
const loading = ref(false)
const dialogVisible = ref(false)
const editing = ref(null)  // null = 新建; Project = 编辑
const saving = ref(false)
const formRef = ref(null)
const defaultRoot = ref('~/.huace_data/workspace')
const workspaceHint = computed(() => `${defaultRoot.value}/<项目名称>`)
const workspacePlaceholder = computed(() => `不填则使用默认目录 ${defaultRoot.value}/<项目名称>`)
const form = reactive({ name: '', workspace_path: '', description: '' })
const rules = {
  name: [
    { required: true, message: '请输入项目名称', trigger: 'blur' },
    { max: 100, message: '不能超过 100 字符', trigger: 'blur' }
  ]
}

async function load() {
  loading.value = true
  try {
    const list = await projectApi.list()
    currentStore.setProjects(list)
  } catch (e) {
    ElMessage.error(e.message || '加载失败')
  } finally {
    loading.value = false
  }
}

// 取全局工作空间根目录（异步）
workspaceApi.getRoot().then(r => { if (r) defaultRoot.value = r })

function openCreate() {
  editing.value = null
  Object.assign(form, { name: '', workspace_path: '', description: '' })
  dialogVisible.value = true
}

function openEdit(p) {
  if (p.isDefault) {
    ElMessage.warning('默认项目禁止编辑')
    return
  }
  editing.value = p
  Object.assign(form, {
    name: p.name,
    workspace_path: p.workspacePath || '',
    description: p.description || ''
  })
  dialogVisible.value = true
}

async function onSubmit() {
  try { await formRef.value.validate() } catch { return }
  saving.value = true
  const data = { ...form, workspace_path: form.workspace_path.trim() }
  const r = editing.value
    ? await projectApi.update(editing.value.id, data)
    : await projectApi.add(data)
  saving.value = false
  if (!r.ok) { ElMessage.error(r.message || '保存失败'); return }
  ElMessage.success(editing.value ? '已保存' : '已创建')
  dialogVisible.value = false
  load()
}

function onDialogClosed() {
  editing.value = null
  formRef.value?.resetFields()
}

async function onDelete(p) {
  if (p.isDefault) { ElMessage.warning('默认项目禁止删除'); return }
  try {
    await ElMessageBox.confirm(
      `确定要删除项目「${p.name}」吗？项目将被软删除（可在数据库恢复）。`,
      '删除项目',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch { return }
  const r = await projectApi.remove(p.id)
  if (!r.ok) { ElMessage.error(r.message); return }
  ElMessage.success('已删除')
  if (currentId.value === p.id) {
    currentStore.setProject(null)
  }
  load()
}

// 监听顶栏项目切换，刷新列表
window.addEventListener('aiqe:project-switched', load)

function onCmd(cmd, p) {
  if (cmd === 'edit') openEdit(p)
  else if (cmd === 'delete') onDelete(p)
}

function onSelect(p) {
  currentStore.setProject(p)
  ElMessage.success(`已切换到「${p.name}」`)
  // 跳工作空间页
  setTimeout(() => router.push({ name: 'Workspace' }), 300)
}

onMounted(load)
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
.project-card {
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  padding: 18px;
  cursor: pointer;
  transition: var(--transition);
  position: relative;
  overflow: hidden;
  height: 100%;
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}
.project-card:hover {
  border-color: var(--color-border-glow);
  transform: translateY(-2px);
  box-shadow: var(--shadow), 0 0 20px rgba(0, 212, 255, 0.15);
}
.project-card.is-current {
  border-color: var(--color-accent);
  box-shadow: 0 0 20px rgba(16, 185, 129, 0.3);
}
.project-card.is-default {
  border-color: rgba(251, 191, 36, 0.4);
}
.card-header {
  display: flex; align-items: flex-start; justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}
.title-row {
  display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0;
}
.folder-icon {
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
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.workspace {
  display: flex; align-items: center; gap: 6px;
  color: var(--color-text-3);
  font-size: 12px;
  font-family: var(--font-mono);
  padding: 6px 10px;
  background: rgba(15, 23, 42, 0.4);
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
}
/* 浅色主题：项目地址底色变浅 */
html[data-theme="light"] .workspace {
  background: rgba(15, 23, 42, 0.04);
}
.workspace .path {
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  font-family: var(--font-mono);
}
.form-tip {
  font-size: 12px;
  color: var(--color-text-3);
  margin-top: 4px;
  line-height: 1.5;
}
.form-tip code {
  font-family: var(--font-mono);
  color: var(--color-primary);
  background: rgba(0, 212, 255, 0.08);
  padding: 1px 4px;
  border-radius: 3px;
}
</style>
