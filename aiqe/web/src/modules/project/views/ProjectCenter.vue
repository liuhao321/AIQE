<template>
  <div class="page-container">
    <!-- 操作栏：标题 + 数量 + 弱化操作提示（左） / 新建按钮（右），底部细分割线 -->
    <div class="page-action-bar">
      <div class="page-title-area">
        <h1 class="page-title">
          项目中心
          <span class="count">共 {{ projects.length }} 个</span>
        </h1>
        <div class="action-hint">
          <el-icon><InfoFilled /></el-icon>
          点击卡片可切换为「当前项目」并跳转到文件管理
        </div>
      </div>
      <el-button type="primary" :icon="Plus" @click="openCreate">新建项目</el-button>
    </div>

    <el-empty v-if="!loading && projects.length === 0" description="暂无项目，点击右上角新建" />

    <!-- 卡片网格：布局与 Skill 中心一致 -->
    <div v-else v-loading="loading" class="project-body">
      <div class="project-grid">
        <article
          v-for="p in projects"
          :key="p.id"
          class="project-card"
          :class="{ 'is-current': currentId === p.id, 'is-default': p.isDefault }"
          @click="onSelect(p)"
        >
          <div class="card-head">
            <div class="card-icon">
              <el-icon><Folder /></el-icon>
            </div>
            <h3 class="card-title" :title="p.name">{{ p.name }}</h3>
            <el-tag v-if="p.isDefault" type="warning" size="small" effect="plain">默认</el-tag>
            <el-tag v-if="currentId === p.id" type="success" size="small" effect="plain">当前</el-tag>
          </div>

          <p class="card-desc">{{ p.description || '（无描述）' }}</p>

          <div class="card-footer">
            <div class="meta-info">
              <div class="meta-row">
                <el-icon class="meta-icon"><FolderOpened /></el-icon>
                <span class="path" :title="p.workspacePath || ''">{{ p.workspacePath || '默认目录' }}</span>
              </div>
            </div>
            <!-- 极简图标操作：阻止冒泡，避免触发卡片选中 -->
            <div class="actions" @click.stop>
              <button class="action-btn" title="编辑" aria-label="编辑" :disabled="p.isDefault" @click="openEdit(p)">
                <el-icon><EditPen /></el-icon>
              </button>
              <button class="action-btn danger" title="删除" aria-label="删除" :disabled="p.isDefault" @click="onDelete(p)">
                <el-icon><Delete /></el-icon>
              </button>
            </div>
          </div>
        </article>
      </div>
    </div>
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
        <!-- <div class="form-tip">
          不填则使用默认目录 <code>{{ workspaceHint }}</code>
        </div> -->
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
import { Plus, Folder, FolderOpened, EditPen, Delete, InfoFilled } from '@element-plus/icons-vue'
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

function onSelect(p) {
  currentStore.setProject(p)
  ElMessage.success(`已切换到「${p.name}」`)
  // 跳工作空间页
  setTimeout(() => router.push({ name: 'Workspace' }), 300)
}

onMounted(load)
</script>

<style scoped>
/* ================= 操作栏：标题 + 提示（左） / 按钮（右），细分割线 ================= */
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
/* 操作提示：弱化的灰色小字 + info 图标 */
.action-hint {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--color-text-3);
}
.action-hint .el-icon { font-size: 14px; }
/* 提示过长换行时，按钮组保持靠右 */
.page-action-bar > .el-button { margin-left: auto; }

/* ================= 卡片网格 ================= */
.project-body { min-height: 160px; }

.project-grid {
  display: grid;
  /* 最小 360px，剩余空间平分 */
  grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
  gap: 20px;
  padding-bottom: 40px;
}

.project-card {
  display: flex;
  flex-direction: column;
  padding: 20px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--bg-surface);
  box-shadow: var(--shadow-sm);
  transition: var(--transition);
  height: 100%;          /* 同一行卡片等高 */
  min-height: 150px;     /* 参考稿：卡片保持一定呼吸高度 */
  cursor: pointer;
}
.project-card:hover {
  border-color: var(--color-border-glow);
  box-shadow: var(--shadow);
  transform: translateY(-2px);
}
.project-card.is-current {
  border-color: var(--color-accent);
  box-shadow: 0 0 20px rgba(16, 185, 129, 0.3);
}
.project-card.is-default { border-color: rgba(251, 191, 36, 0.4); }

/* 卡片头：图标 + 标题 + 状态 tag（垂直居中，对齐参考稿） */
.card-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}
.card-icon {
  width: 32px;
  height: 32px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius);
  background: var(--bg-surface-2);
  border: 1px solid var(--color-border);
  color: var(--color-text-2);
  font-size: 15px;
}
.card-title {
  margin: 0;
  flex: 1;
  min-width: 0;
  font-size: 15px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--color-text);
  /* 标题单行省略（悬停看全名） */
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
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
  overflow: hidden;
}
.meta-icon { font-size: 12px; flex-shrink: 0; }
.meta-row .path {
  font-family: var(--font-mono);
  overflow: hidden; text-overflow: ellipsis;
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
