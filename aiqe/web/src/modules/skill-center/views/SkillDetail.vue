<template>
  <div class="page-container">
    <!-- 未选项目：引导 -->
    <div v-if="!projectId" class="glass-card">
      <el-empty description="请先到「项目列表」选择一个当前项目">
        <el-button type="primary" @click="goProjectCenter">前往项目列表</el-button>
      </el-empty>
    </div>

    <!-- ============================================================
         编辑 / 查看视图：布局参考 automation-plan 编辑页
         （紧凑卡片 + 卡片头操作按钮 + 可折叠分区）
         ============================================================ -->
    <div v-else v-loading="loading" class="edit-page">
      <!-- 读不到（不存在 / 被删） -->
      <div v-if="errorMsg" class="glass-card">
        <el-empty :description="errorMsg">
          <el-button type="primary" @click="goBack">返回列表</el-button>
        </el-empty>
      </div>

      <template v-else-if="skill">
        <!-- 基本信息：可折叠（默认收起），头部右侧挂 查看/编辑 tag + 返回 + 保存 -->
        <div class="edit-card">
          <div class="edit-card-header clickable" @click="basicCollapsed = !basicCollapsed">
            <el-icon><Document /></el-icon>
            <span>基本信息</span>
            <span v-if="basicCollapsed && skill.name" class="basic-brief" :title="skill.name">
              {{ skill.name }}
            </span>
            <span class="grow" />
            <el-tag v-if="readonly" size="small" type="info" effect="plain">查看</el-tag>
            <el-tag v-else size="small" type="primary" effect="plain">编辑</el-tag>
            <el-button size="small" :icon="ArrowLeft" @click.stop="goBack">返回列表</el-button>
            <el-button
              v-if="!readonly"
              size="small"
              type="primary"
              :icon="Check"
              :loading="saving"
              :disabled="!dirty"
              @click.stop="onSave"
            >保存</el-button>
            <el-icon class="fold-arrow" :class="{ collapsed: basicCollapsed }"><ArrowDown /></el-icon>
          </div>
          <el-form v-show="!basicCollapsed" label-position="top" class="edit-form compact">
            <div class="basic-row">
              <el-form-item label="名称" class="fi-name">
                <el-input :model-value="skill.name" disabled class="mono" />
              </el-form-item>
              <el-form-item label="文件信息" class="fi-meta">
                <div class="meta-line mono">
                  {{ skill.path }} · {{ skill.fileCount }} 个文件 · 更新于 {{ formatTime(skill.updatedAt) }}
                </div>
              </el-form-item>
            </div>
            <el-form-item label="说明">
              <el-input
                v-model="form.description"
                type="textarea"
                :rows="2"
                :disabled="readonly"
                maxlength="500"
                show-word-limit
                placeholder="用一句话说明这个技能做什么"
              />
              <div class="form-tip">保存后写入 SKILL.md 的 frontmatter（<code class="mono">description</code>）</div>
            </el-form-item>
          </el-form>
        </div>

        <!-- SKILL.md 正文：占满剩余高度 -->
        <div class="edit-card content-card">
          <div class="edit-card-header">
            <el-icon><EditPen /></el-icon>
            <span>SKILL.md 正文</span>
            <span class="grow" />
            <el-radio-group v-model="viewMode" size="small" class="mode-switch">
              <el-radio-button value="split">分屏</el-radio-button>
              <el-radio-button value="source">源码</el-radio-button>
              <el-radio-button value="preview">预览</el-radio-button>
            </el-radio-group>
          </div>

          <div class="md-body" :class="viewMode">
            <textarea
              v-if="viewMode !== 'preview'"
              v-model="form.content"
              class="md-source mono"
              spellcheck="false"
              :readonly="readonly"
              :placeholder="readonly ? '' : '在这里写 SKILL.md 的正文（Markdown）'"
            ></textarea>
            <div v-if="viewMode !== 'source'" class="md-preview" v-html="previewHtml"></div>
          </div>

          <div class="editor-foot">
            <span class="text-3">{{ form.content.length }} 字符</span>
            <el-tag v-if="dirty" size="small" type="warning" effect="plain">未保存</el-tag>
            <el-tag v-else-if="savedAt" size="small" type="success" effect="plain">已保存</el-tag>
            <div class="grow"></div>
            <span class="text-3 form-tip-inline">名称即目录名（<code class="mono">.aiqe/skills/&lt;名称&gt;/</code>），创建后不可修改</span>
          </div>
        </div>

        <!-- 原文：可折叠（默认收起） -->
        <div class="edit-card">
          <div class="edit-card-header clickable" @click="rawCollapsed = !rawCollapsed">
            <el-icon><Tickets /></el-icon>
            <span>SKILL.md 全文（含 frontmatter）</span>
            <span class="grow" />
            <el-icon class="fold-arrow" :class="{ collapsed: rawCollapsed }"><ArrowDown /></el-icon>
          </div>
          <pre v-show="!rawCollapsed" class="raw-content mono">{{ skill.raw || '（该 Skill 没有 SKILL.md）' }}</pre>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Check, ArrowLeft, Document, EditPen, Tickets, ArrowDown } from '@element-plus/icons-vue'
import { skillApi } from '../../../api/skill.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { renderMarkdown } from '../../chat/markdown.js'

const route = useRoute()
const router = useRouter()
const projectStore = useCurrentProjectStore()

const projectId = computed(() => projectStore.currentProjectId || '')

// 名称来自路由参数（vue-router 已解码）；mode=view 为只读，mode=edit 可编辑
const skillName = computed(() => String(route.params.name || ''))
const readonly = computed(() => route.query.mode !== 'edit')

const skill = ref(null)
const loading = ref(false)
const saving = ref(false)
const errorMsg = ref('')
const savedAt = ref(0)
const viewMode = ref('split')
// 折叠状态（参考 automation-plan 编辑页：基本信息默认收起）
const basicCollapsed = ref(true)
const rawCollapsed = ref(true)

// 表单用 reactive：模板里一律写 form.xxx（不要写 form.value.xxx）
const form = reactive({
  description: '',
  content: ''
})

// 初始值（用于算「未保存」）
const original = reactive({ description: '', content: '' })

const dirty = computed(
  () => form.description !== original.description || form.content !== original.content
)

const previewHtml = computed(() => renderMarkdown(form.content || ''))

async function load() {
  if (!projectId.value || !skillName.value) return
  loading.value = true
  errorMsg.value = ''
  try {
    const data = await skillApi.find(projectId.value, skillName.value)
    if (!data) {
      skill.value = null
      errorMsg.value = `Skill「${skillName.value}」不存在或已被删除`
      return
    }
    skill.value = data
    form.description = data.description || ''
    form.content = data.content || ''
    original.description = form.description
    original.content = form.content
    savedAt.value = 0
  } catch (e) {
    skill.value = null
    errorMsg.value = e.message || '读取 Skill 失败'
  } finally {
    loading.value = false
  }
}

async function onSave() {
  saving.value = true
  try {
    const r = await skillApi.update(projectId.value, skillName.value, {
      description: form.description.trim(),
      content: form.content
    })
    if (!r.ok) {
      ElMessage.error(r.message || '保存失败')
      return
    }
    const d = r.skill || {}
    skill.value = { ...(skill.value || {}), ...d }
    form.description = d.description ?? form.description
    form.content = d.content ?? form.content
    original.description = form.description
    original.content = form.content
    savedAt.value = Date.now()
    ElMessage.success('已保存')
  } catch (e) {
    ElMessage.error(e.message || '保存失败')
  } finally {
    saving.value = false
  }
}

function goBack() {
  router.push({ name: 'SkillCenter' }).catch(() => {})
}

function goProjectCenter() {
  router.push({ name: 'ProjectCenterList' }).catch(() => {})
}

// 切项目 → 该项目下多半没有这个 Skill，直接回列表；
// 首次拿到项目 id（直接刷新 URL 时 store 晚于本组件挂载）→ 补一次加载
watch(projectId, (id, old) => {
  if (!old) {
    load()
    return
  }
  if (id !== old) goBack()
})

// 路由参数变化（同名 Skill 被重新打开）→ 重新加载
watch(skillName, () => {
  skill.value = null
  errorMsg.value = ''
  load()
})

// === 工具 ===
function formatTime(ts) {
  if (!ts) return '-'
  const d = new Date(ts)
  const p = (n) => (n < 10 ? '0' + n : '' + n)
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

onMounted(load)
</script>

<style scoped>
/* ============================================================
   编辑视图：紧凑卡片布局（与 automation-plan 编辑页一致）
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
.edit-card-header.clickable { cursor: pointer; user-select: none; }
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

/* 基本信息：名称 + 文件信息一行 */
.basic-row {
  display: flex; align-items: flex-start; gap: 16px;
}
.basic-row .fi-name { flex: 1; min-width: 0; }
.basic-row .fi-meta { flex: 1.4; min-width: 0; }
.meta-line {
  font-size: 12px;
  color: var(--color-text-2);
  line-height: 32px;
  word-break: break-all;
}

.form-tip {
  font-size: 12px;
  color: var(--color-text-3);
  margin-top: 4px;
  line-height: 1.5;
}
.form-tip code { color: var(--color-primary); }
.form-tip-inline code { color: var(--color-primary); }

/* ============================================================
   SKILL.md 编辑器
   ============================================================ */
.content-card {
  flex: 1; min-height: 0;
  display: flex; flex-direction: column;
}
.content-card .edit-card-header { flex-shrink: 0; }

.md-body {
  display: flex;
  gap: 12px;
  flex: 1;
  min-height: 320px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--bg-surface);
  overflow: hidden;
}
.md-source {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  resize: vertical;
  padding: 12px 14px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--color-text);
  background: transparent;
  font-family: var(--font-mono);
}
.md-source[readonly] { color: var(--color-text-2); }
.md-preview {
  flex: 1;
  min-width: 0;
  overflow: auto;
  padding: 12px 14px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--color-text);
  border-left: 1px solid var(--color-border);
}
.md-body.source-only .md-preview { display: none; }
.md-body.preview-only .md-source { display: none; }
.md-body.preview-only .md-preview { border-left: none; }
.md-preview :deep(pre) {
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--bg-surface-2);
  border: 1px solid var(--color-border);
  overflow: auto;
}
.md-preview :deep(code) { font-family: var(--font-mono); }
.md-preview :deep(h1),
.md-preview :deep(h2),
.md-preview :deep(h3) { color: var(--color-text); margin: 12px 0 6px; }
.md-preview :deep(p) { margin: 6px 0; }
.md-preview :deep(ul),
.md-preview :deep(ol) { padding-left: 22px; margin: 6px 0; }
.md-preview :deep(a) { color: var(--color-primary); }

.editor-foot {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
  font-size: 12px;
}
.editor-foot .grow { flex: 1; }
.editor-foot .form-tip-inline {
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

/* ============================================================
   全文折叠块
   ============================================================ */
.raw-content {
  margin: 0;
  padding: 12px;
  max-height: 320px;
  overflow: auto;
  font-size: 12px;
  line-height: 1.7;
  color: var(--color-text);
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
