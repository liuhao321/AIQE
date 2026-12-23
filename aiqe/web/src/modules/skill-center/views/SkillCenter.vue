<template>
  <div class="page-container">
    <!-- 操作栏：标题 + 数量 + 「!」悬停提示（左） / 按钮组（右），底部细分割线 -->
    <div class="page-action-bar">
      <div class="page-title-area">
        <h1 class="page-title">
          Skill 中心
          <span v-if="projectId" class="count">共 {{ rows.length }} 个 Skill</span>
          <el-tooltip placement="bottom" effect="dark" popper-class="action-hint-popper">
            <template #content>
              <span v-if="projectId">
                当前项目 {{ projectStore.currentProject?.name }}，每个 Skill 是一个独立目录，
                内含一份 <code>SKILL.md</code>，文件落盘到 <code>{{ skillsDirLabel }}</code>
              </span>
              <span v-else>请先到「项目列表」选择一个当前项目</span>
            </template>
            <el-icon class="hint-icon"><InfoFilled /></el-icon>
          </el-tooltip>
        </h1>
      </div>
      <div class="right-actions">
        <el-button :icon="Refresh" :loading="loading" @click="load" :disabled="!projectId">刷新</el-button>
        <el-upload
          action="#"
          accept=".zip"
          :show-file-list="false"
          :disabled="uploading || !projectId"
          :before-upload="beforeUpload"
          :http-request="onUploadRequest"
        >
          <el-button :icon="Upload" :loading="uploading" :disabled="!projectId">上传技能包</el-button>
        </el-upload>
        <el-button type="primary" :icon="Plus" @click="openCreate" :disabled="!projectId">新增 Skill</el-button>
      </div>
    </div>

    <!-- 未选项目：引导 -->
    <div v-if="!projectId" class="glass-card">
      <el-empty description="请先到「项目列表」选择一个当前项目">
        <el-button type="primary" @click="goProjectCenter">前往项目列表</el-button>
      </el-empty>
    </div>

    <!-- 列表 -->
    <div v-loading="loading" class="skill-body">
        <el-empty
          v-if="!loading && !rows.length"
          description="当前项目还没有 Skill，点击「新增 Skill」创建，或用「上传技能包」导入 zip"
        />
        <div v-else class="skill-grid">
          <article v-for="row in rows" :key="row.name" class="skill-card">
            <div class="card-head">
              <div class="card-icon">
                <el-icon><Files /></el-icon>
              </div>
              <h3 class="card-title" :title="row.name">{{ row.name }}</h3>
            </div>

            <p class="card-desc">{{ row.description || '（无说明）' }}</p>

            <div class="card-footer">
              <div class="meta-info">
                <div class="meta-row">
                  <el-icon class="meta-icon"><Clock /></el-icon>
                  <span>{{ formatDate(row.updatedAt) }}</span>
                </div>
                <div class="meta-row">
                  <el-icon class="meta-icon"><Document /></el-icon>
                  <span>{{ row.fileCount }} 个文件</span>
                </div>
              </div>
              <div class="actions">
                <button class="action-btn" title="查看" aria-label="查看" @click="goDetail(row, 'view')">
                  <el-icon><View /></el-icon>
                </button>
                <button class="action-btn" title="编辑" aria-label="编辑" @click="goDetail(row, 'edit')">
                  <el-icon><EditPen /></el-icon>
                </button>
                <button class="action-btn danger" title="删除" aria-label="删除" @click="onDelete(row)">
                  <el-icon><Delete /></el-icon>
                </button>
              </div>
            </div>
          </article>
        </div>
      </div>

    <!-- 新增 Skill -->
    <el-dialog
      v-model="dialogVisible"
      title="新增 Skill"
      width="640px"
      :close-on-click-modal="false"
      @closed="onDialogClosed"
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-form-item label="名称" prop="name">
          <el-input v-model="form.name" placeholder="例如：login-case-gen" maxlength="100" show-word-limit />
          <div class="form-tip">作为目录名创建于 <code class="mono">.aiqe/skills/</code> 下</div>
        </el-form-item>
        <el-form-item label="描述" prop="description">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="2"
            placeholder="用一句话说明这个技能做什么"
            maxlength="500"
            show-word-limit
          />
        </el-form-item>
        <el-form-item label="内容" prop="content">
          <el-input
            v-model="form.content"
            type="textarea"
            :rows="10"
            placeholder="SKILL.md 的正文（Markdown）"
          />
          <div class="form-tip">保存后会生成带描述的 <code class="mono">SKILL.md</code>（frontmatter + 正文）</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="onSubmit">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onActivated } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Refresh, Plus, Upload, View, EditPen, Delete, Files, Clock, Document, InfoFilled
} from '@element-plus/icons-vue'
import { skillApi } from '../../../api/skill.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'

const router = useRouter()
const projectStore = useCurrentProjectStore()

const projectId = computed(() => projectStore.currentProjectId || '')
const skillsDirLabel = computed(() => {
  const p = projectStore.currentProject?.workspacePath
  return p ? `${p}\\.aiqe\\skills` : '.aiqe\\skills'
})

const rows = ref([])
const loading = ref(false)
const saving = ref(false)
const uploading = ref(false)

const dialogVisible = ref(false)
const formRef = ref(null)

// 表单用 reactive：模板里一律写 form.xxx（不要写 form.value.xxx）
const form = reactive({
  name: '',
  description: '',
  content: ''
})

const rules = {
  name: [
    { required: true, message: '请输入 Skill 名称', trigger: 'blur' },
    { max: 100, message: '不能超过 100 字符', trigger: 'blur' }
  ]
}

async function load() {
  if (!projectId.value) {
    rows.value = []
    return
  }
  loading.value = true
  try {
    const data = await skillApi.list(projectId.value)
    rows.value = Array.isArray(data) ? data : []
  } catch (e) {
    rows.value = []
    ElMessage.error(e.message || '加载 Skill 列表失败')
  } finally {
    loading.value = false
  }
}

function openCreate() {
  Object.assign(form, { name: '', description: '', content: '' })
  dialogVisible.value = true
}

function onDialogClosed() {
  formRef.value?.clearValidate()
}

async function onSubmit() {
  try { await formRef.value.validate() } catch { return }
  saving.value = true
  try {
    const r = await skillApi.add(projectId.value, {
      name: form.name.trim(),
      description: form.description.trim(),
      content: form.content
    })
    if (!r.ok) {
      ElMessage.error(r.message || '创建失败')
      return
    }
    ElMessage.success('已创建')
    dialogVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e.message || '创建失败')
  } finally {
    saving.value = false
  }
}

/** 跳到详情页：mode=view 只读 / mode=edit 可编辑 */
function goDetail(row, mode) {
  router.push({
    name: 'SkillDetail',
    params: { name: row.name },
    query: { mode }
  }).catch(() => {})
}

async function onDelete(row) {
  try {
    await ElMessageBox.confirm(
      `确定要删除 Skill「${row.name}」吗？整个目录（含 SKILL.md）会被永久删除。`,
      '删除 Skill',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch { return }   // 用户取消
  const r = await skillApi.remove(projectId.value, row.name)
  if (!r.ok) {
    ElMessage.error(r.message || '删除失败')
    return
  }
  ElMessage.success('已删除')
  await load()
}

// ---------- 上传技能包 ----------
function beforeUpload(file) {
  const name = (file.name || '').toLowerCase()
  if (!name.endsWith('.zip')) {
    ElMessage.error('只支持 .zip 格式的技能包')
    return false
  }
  return true
}

async function onUploadRequest({ file, onSuccess, onError }) {
  const raw = file.raw || file
  uploading.value = true
  try {
    const r = await skillApi.upload(projectId.value, raw)
    if (!r.ok) {
      ElMessage.error(r.message || '上传失败')
      onError?.(new Error(r.message || '上传失败'))
      return
    }
    ElMessage.success(r.message || '导入成功')
    onSuccess?.(r.data)
    await load()
  } catch (e) {
    ElMessage.error(e.message || '上传失败')
    onError?.(e)
  } finally {
    uploading.value = false
  }
}

function goProjectCenter() {
  router.push({ name: 'ProjectCenterList' }).catch(() => {})
}

// === 工具 ===
/** 卡片上的时间：2026-08-11 21:46 */
function formatDate(ts) {
  if (!ts) return '-'
  const d = new Date(ts)
  const p = (n) => (n < 10 ? '0' + n : '' + n)
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

// 切项目 → 重新加载该项目的 Skill
watch(projectId, (id) => {
  if (id) load()
  else rows.value = []
})

onMounted(load)

// 从详情页返回时（keep-alive 缓存住了列表）重新拉一次，
// 保证「更新时间 / 文件数 / 顶部统计的数量」都是最新的
let firstActivated = true
onActivated(() => {
  if (firstActivated) {
    // 首次挂载时 onMounted 已经拉过了，别重复请求
    firstActivated = false
    return
  }
  load()
})
</script>

<style scoped>
/* ================= 操作栏（与环境页一致） ================= */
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
.right-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}

/* ================= 卡片网格 ================= */
.skill-body { min-height: 160px; }

.skill-grid {
  display: grid;
  /* 最小 320px，剩余空间平分 */
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 20px;
  padding-bottom: 40px;
}

.skill-card {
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
.skill-card:hover {
  border-color: var(--color-border-glow);
  box-shadow: var(--shadow);
  transform: translateY(-2px);
}

/* 卡片头：图标 + 标题 */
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
.action-btn.danger:hover {
  background: rgba(244, 63, 94, 0.12);
  border-color: rgba(244, 63, 94, 0.35);
  color: var(--color-danger);
}

/* ================= 表单提示 ================= */
.form-tip {
  font-size: 12px;
  color: var(--color-text-3);
  margin-top: 4px;
  line-height: 1.5;
}
.form-tip code { color: var(--color-primary); }
</style>
