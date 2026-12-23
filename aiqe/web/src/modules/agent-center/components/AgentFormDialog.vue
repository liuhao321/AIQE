<template>
  <el-dialog
    v-model="visible"
    class="agent-dialog"
    width="680px"
    align-center
    :show-close="false"
    :close-on-click-modal="false"
    @closed="onClosed"
  >
    <!-- 弹窗头部：标题 + 副标题 + 关闭 -->
    <template #header>
      <div class="dlg-head">
        <div class="dlg-head-text">
          <div class="dlg-title">{{ dialogTitle }}</div>
          <div class="dlg-sub">{{ dialogSubtitle }}</div>
        </div>
        <button type="button" class="dlg-close" title="关闭" @click="closeDialog">
          <el-icon><Close /></el-icon>
        </button>
      </div>
    </template>

    <div v-loading="optionsLoading" class="agent-body">
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top" class="agent-form">

        <!-- ========== 基本信息 ========== -->
        <section class="form-section">
          <div class="section-title">基本信息</div>

          <el-form-item label="智能体名称" prop="name">
            <el-input
              v-model="form.name"
              placeholder="例如：APP测试智能体工具"
              maxlength="100"
              show-word-limit
            />
            <div class="form-tip">
              <template v-if="isEdit">改名只改配置里的名称，工作空间目录不变</template>
              <!-- <template v-else>提交后会在 <code class="mono">.aiqe/agents/</code> 下自动创建工作空间目录</template> -->
            </div>
          </el-form-item>

          <el-form-item label="系统提示词" prop="system_prompt">
            <el-input
              v-model="form.system_prompt"
              type="textarea"
              :rows="3"
              placeholder="给这个智能体的系统提示词（选填）"
            />
            <!-- <div class="form-tip">写入配置的 <code class="mono">system_prompt</code> 字段（可多行）</div> -->
          </el-form-item>
        </section>

        <div class="divider" />

        <!-- ========== 资源绑定 ========== -->
        <section class="form-section">
          <div class="section-title">资源绑定</div>

          <el-form-item label="绑定模型">
            <el-select
              v-model="form.model"
              placeholder="选择要绑定的模型"
              filterable
              clearable
              value-on-clear=""
              :loading="optionsLoading"
              class="w-full"
            >
              <el-option
                v-for="m in modelChoices"
                :key="m.id"
                :value="m.id"
                :label="m.label"
              >
                <div class="opt-row">
                  <span class="opt-name" :class="{ 'opt-missing': m.missing }">{{ m.label }}</span>
                  <span class="opt-desc">{{ m.desc }}</span>
                </div>
              </el-option>
            </el-select>
            
          </el-form-item>

          <el-form-item>
            <!-- SKILL / MCP 子页签 -->
            <div class="tab-container">
              <button
                type="button"
                class="tab-btn"
                :class="{ active: bindTab === 'skill' }"
                @click="bindTab = 'skill'"
              >绑定 SKILL</button>
              <button
                type="button"
                class="tab-btn"
                :class="{ active: bindTab === 'mcp' }"
                @click="bindTab = 'mcp'"
              >绑定 MCP</button>
              <button
                type="button"
                class="tab-btn"
                :class="{ active: bindTab === 'prompts' }"
                @click="bindTab = 'prompts'"
              >绑定提示词</button>
            </div>

            <!-- 绑定 SKILL -->
            <template v-if="bindTab === 'skill'">
              <el-select
                v-model="form.skills"
                multiple
                filterable
                collapse-tags
                collapse-tags-tooltip
                placeholder="勾选要绑定的 Skill（可多选）"
                :loading="optionsLoading"
                class="w-full"
              >
                <el-option
                  v-for="s in skillChoices"
                  :key="s.name"
                  :value="s.name"
                  :label="s.name"
                >
                  <!-- 选项只显示名称；描述悬停后以 tooltip 展示（最多 5 行，超出可滚动） -->
                  <el-tooltip
                    placement="right"
                    :show-after="300"
                    :disabled="!s.desc"
                  >
                    <template #content>
                      <div class="skill-desc-tip">{{ s.desc }}</div>
                    </template>
                    <div class="opt-name" :class="{ 'opt-missing': s.missing }">{{ s.name }}</div>
                  </el-tooltip>
                </el-option>
              </el-select>
              <div class="form-tip">
                来自当前项目 <code class="mono">.aiqe/skills/</code> 下的 Skill（共 {{ skillOptions.length }} 个），
                已选 {{ form.skills.length }} 个
              </div>
              <div v-if="form.skills.length" class="selected-tags">
                <span v-for="s in form.skills" :key="s" class="tag">
                  {{ s }}
                  <button type="button" class="tag-close" title="解绑" @click="removeBind('skills', s)">×</button>
                </span>
              </div>
            </template>

            <!-- 绑定 MCP -->
            <template v-else-if="bindTab === 'mcp'">
              <el-select
                v-model="form.mcp"
                multiple
                filterable
                collapse-tags
                collapse-tags-tooltip
                placeholder="勾选要绑定的 MCP（可多选）"
                :loading="optionsLoading"
                class="w-full"
              >
                <el-option
                  v-for="m in mcpChoices"
                  :key="m.name"
                  :value="m.name"
                  :label="m.name"
                >
                  <div class="opt-row">
                    <span class="opt-name" :class="{ 'opt-missing': m.missing }">{{ m.name }}</span>
                    <span class="opt-desc">{{ m.desc }}</span>
                  </div>
                </el-option>
              </el-select>
              <div class="form-tip">
                来自当前项目 <code class="mono">.aiqe/mcp/</code> 下的 MCP（共 {{ mcpOptions.length }} 个），
                已选 {{ form.mcp.length }} 个
              </div>
              <div v-if="form.mcp.length" class="selected-tags">
                <span v-for="m in form.mcp" :key="m" class="tag">
                  {{ m }}
                  <button type="button" class="tag-close" title="解绑" @click="removeBind('mcp', m)">×</button>
                </span>
              </div>
            </template>

            <!-- 绑定提示词 -->
            <template v-else>
              <el-select
                v-model="form.prompts"
                multiple
                filterable
                collapse-tags
                collapse-tags-tooltip
                placeholder="勾选要绑定的任务提示词（可多选）"
                :loading="optionsLoading"
                class="w-full"
              >
                <el-option
                  v-for="p in promptOptions"
                  :key="p.id"
                  :value="p.name"
                  :label="p.name"
                >
                  <div class="opt-row">
                    <span class="opt-name">{{ p.name }}</span>
                    <span class="opt-desc">{{ p.contentSummary }}</span>
                  </div>
                </el-option>
              </el-select>
              <div class="form-tip">
                来自提示词中心（共 {{ promptOptions.length }} 个），
                已选 {{ form.prompts.length }} 个
              </div>
              <div v-if="form.prompts.length" class="selected-tags">
                <span v-for="p in form.prompts" :key="p" class="tag">
                  {{ p }}
                  <button type="button" class="tag-close" title="解绑" @click="removeBind('prompts', p)">×</button>
                </span>
              </div>
              <div class="form-tip">
                绑定的提示词会在每次对话时作为**系统提示词**注入智能体（与 Skill 协同：提示词讲方法论，Skill 给工具与产出规范）。
              </div>
            </template>
          </el-form-item>

          <el-empty
            v-if="!optionsLoading && !skillOptions.length && !mcpOptions.length && !promptOptions.length"
            description="当前项目还没有 Skill / MCP，可先到「Skill 中心」「MCP 中心」创建"
            :image-size="70"
          />
        </section>

        <div class="divider" />

        <!-- ========== 说明 ========== -->
        <section class="form-section">
          <el-form-item label="说明" prop="description">
            <el-input
              v-model="form.description"
              type="textarea"
              :rows="2"
              placeholder="用一句话说明这个智能体做什么（选填）"
              maxlength="500"
              show-word-limit
            />
          </el-form-item>
        </section>
      </el-form>
    </div>

    <template #footer>
      <div class="dlg-footer">
        <el-button @click="closeDialog">取消</el-button>
        <el-button type="primary" :loading="saving" @click="onSubmit">
          {{ isEdit ? '保存' : '创建' }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Close } from '@element-plus/icons-vue'
import { agentApi } from '../../../api/agent.js'
import { modelApi } from '../../../api/model.js'
import { skillApi } from '../../../api/skill.js'
import { mcpApi } from '../../../api/mcp.js'
import { promptApi } from '../../../api/prompt.js'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  /** 弹窗模式：create=新增 / edit=编辑 */
  mode: { type: String, default: 'create' },
  /** 当前项目 id（所有接口都要带） */
  projectId: { type: String, default: '' },
  /** 正在编辑的智能体（列表行对象） */
  agent: { type: Object, default: null }
})

const emit = defineEmits(['update:modelValue', 'saved'])

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v)
})

const formRef = ref(null)
const saving = ref(false)
const optionsLoading = ref(false)

// 绑定项的候选项
const modelOptions = ref([])
const skillOptions = ref([])
const mcpOptions = ref([])
/** 提示词候选项（提示词中心，全局） */
const promptOptions = ref([])

// 资源绑定里的子页签：skill = 绑定 SKILL / mcp = 绑定 MCP
const bindTab = ref('skill')

// 表单用 reactive：模板里一律写 form.xxx（不要写 form.value.xxx）
const form = reactive({
  name: '',
  description: '',
  system_prompt: '',
  model: '',
  skills: [],
  mcp: [],
  prompts: []
})

const rules = {
  name: [
    { required: true, message: '请输入智能体名称', trigger: 'blur' },
    { max: 100, message: '不能超过 100 字符', trigger: 'blur' }
  ]
}

const isEdit = computed(() => props.mode === 'edit')

const dialogTitle = computed(() => (isEdit.value ? '编辑智能体' : '新增智能体'))

const dialogSubtitle = computed(() => {
  if (isEdit.value) return `修改「${props.agent?.name || ''}」的配置`
  return '在 .aiqe/agents/ 下新建一个智能体工作空间'
})

// ---------- 下拉候选项 ----------

/**
 * 「已失效」项快照：打开弹窗时，绑定过但中心里已经不存在的条目。
 * 用快照而不是直接依赖 form.skills / form.model —— 否则用户每勾选一次，
 * 选项列表就会重建，正在展开的下拉框会被干扰。
 */
const missingModels = ref([])
const missingSkills = ref([])
const missingMcps = ref([])

/** 模型候选项（模型中心是全局的） */
const modelChoices = computed(() => {
  const list = modelOptions.value.map(m => ({
    id: m.id,
    label: m.name,
    desc: [m.provider, m.modelCode].filter(Boolean).join(' · '),
    missing: false
  }))
  for (const id of missingModels.value) {
    list.push({ id, label: id, desc: '已失效（模型中心里已不存在）', missing: true })
  }
  return list
})

/** Skill 候选项（当前项目 .aiqe/skills 下） */
const skillChoices = computed(() => {
  const list = skillOptions.value.map(s => ({
    name: s.name,
    desc: s.description || '',
    missing: false
  }))
  for (const n of missingSkills.value) {
    list.push({ name: n, desc: '已失效（Skill 中心里已不存在）', missing: true })
  }
  return list
})

/** MCP 候选项（当前项目 .aiqe/mcp 下） */
const mcpChoices = computed(() => {
  const list = mcpOptions.value.map(m => ({
    name: m.name,
    desc: [m.type, m.description].filter(Boolean).join(' · '),
    missing: false
  }))
  for (const n of missingMcps.value) {
    list.push({ name: n, desc: '已失效（MCP 中心里已不存在）', missing: true })
  }
  return list
})

/** 拉取三个中心的候选项（模型全局 / Skill+MCP 按项目） */
let optionsSeq = 0
async function loadOptions() {
  if (!props.projectId) return
  const seq = ++optionsSeq
  optionsLoading.value = true
  try {
    const [models, skills, mcps, prompts] = await Promise.all([
      modelApi.list().catch(() => []),
      skillApi.list(props.projectId).catch(() => []),
      mcpApi.list(props.projectId).catch(() => []),
      promptApi.list().catch(() => [])
    ])
    // 序号守卫：连续开关弹窗时，先发出的响应后到，不能覆盖后开的那次
    if (seq !== optionsSeq) return
    modelOptions.value = Array.isArray(models) ? models : []
    skillOptions.value = Array.isArray(skills) ? skills : []
    mcpOptions.value = Array.isArray(mcps) ? mcps : []
    promptOptions.value = Array.isArray(prompts) ? prompts : []

    // 已绑定、但中心里已经没有的条目 → 补进候选项（保证编辑时能回显）
    missingModels.value = form.model && !modelOptions.value.some(m => m.id === form.model)
      ? [form.model]
      : []
    missingSkills.value = form.skills.filter(n => !skillOptions.value.some(s => s.name === n))
    missingMcps.value = form.mcp.filter(n => !mcpOptions.value.some(m => m.name === n))
  } finally {
    if (seq === optionsSeq) optionsLoading.value = false
  }
}

// ---------- 打开 / 关闭 ----------

/** 新增：字段全部为空 */
function resetForCreate() {
  Object.assign(form, { name: '', description: '', system_prompt: '', model: '', skills: [], mcp: [], prompts: [] })
  missingModels.value = []
  missingSkills.value = []
  missingMcps.value = []
  bindTab.value = 'skill'
  formRef.value?.clearValidate()
}

/** 编辑：回显原值 */
function fillForEdit() {
  const row = props.agent || {}
  Object.assign(form, {
    name: row.name || '',
    description: row.description || '',
    system_prompt: row.systemPrompt || '',
    model: row.model || '',
    // 复制一份，别和列表里的数组共用引用
    skills: [...(row.skills || [])],
    mcp: [...(row.mcp || [])],
    prompts: [...(row.prompts || [])]
  })
  missingModels.value = []
  missingSkills.value = []
  missingMcps.value = []
  bindTab.value = 'skill'
  formRef.value?.clearValidate()
}

watch(
  () => [props.modelValue, props.mode, props.agent?.id],
  () => {
    if (!props.modelValue) return
    if (isEdit.value) fillForEdit()
    else resetForCreate()
    loadOptions()
  },
  { immediate: true }
)

function closeDialog() {
  emit('update:modelValue', false)
}

function onClosed() {
  formRef.value?.clearValidate()
}

// ---------- 绑定项 ----------

/** 标签上的 ×：解绑一项 */
function removeBind(field, name) {
  const idx = form[field].indexOf(name)
  if (idx > -1) form[field].splice(idx, 1)
}

// ---------- 提交 ----------

async function onSubmit() {
  if (!props.projectId) {
    ElMessage.error('请先选择当前项目')
    return
  }
  try { await formRef.value.validate() } catch { return }

  const payload = {
    name: form.name.trim(),
    description: form.description.trim(),
    system_prompt: form.system_prompt,
    model: form.model || '',
    skills: [...form.skills],
    mcp: [...form.mcp],
    prompts: [...form.prompts]
  }

  saving.value = true
  try {
    const r = isEdit.value
      ? await agentApi.update(props.projectId, props.agent.id, payload)
      : await agentApi.add(props.projectId, payload)
    if (!r.ok) {
      ElMessage.error(r.message || (isEdit.value ? '保存失败' : '创建失败'))
      return
    }
    ElMessage.success(isEdit.value ? '已保存' : '已创建')
    emit('saved')
    closeDialog()
  } catch (e) {
    ElMessage.error(e.message || (isEdit.value ? '保存失败' : '创建失败'))
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
/* ===== 弹窗容器（Teleport 到 body，需用 :global 限定 .agent-dialog） ===== */
:global(.el-dialog.agent-dialog) {
  --el-dialog-padding-primary: 0px;
  --el-dialog-border-radius: 16px;
  overflow: hidden;
}
:global(.el-dialog.agent-dialog .el-dialog__header) {
  padding: 20px 24px 12px;
}
:global(.el-dialog.agent-dialog .el-dialog__body) {
  padding: 4px 24px 20px;
  max-height: 70vh;
  overflow-y: auto;
}
:global(.el-dialog.agent-dialog .el-dialog__footer) {
  padding: 14px 24px;
  background: var(--bg-surface-2);
  border-top: 1px solid var(--color-border);
}
/* 注意：:global() 必须包住整条选择器 —— 若写成 "html[data-theme=light] :global(...)"，
   Vue 的 scoped 编译器会把前缀丢掉，浅色样式会泄漏到深色主题 */
:global(html[data-theme="light"] .el-dialog.agent-dialog .el-dialog__footer) {
  background: #fafafa;
}

/* ===== 头部 ===== */
.dlg-head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}
.dlg-head-text { flex: 1; min-width: 0; }
.dlg-title {
  font-size: 18px;
  font-weight: 600;
  color: var(--color-text);
  line-height: 1.3;
}
.dlg-sub {
  font-size: 12.5px;
  color: var(--color-text-3);
  margin-top: 4px;
}
.dlg-close {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  margin: -4px -6px 0 0;
  border-radius: 6px;
  color: var(--color-text-3);
  font-size: 16px;
  transition: background 0.2s, color 0.2s;
}
.dlg-close:hover {
  background: var(--bg-hover);
  color: var(--color-text);
}

/* ===== 主体 ===== */
.agent-body { min-height: 60px; }
.agent-form :deep(.el-form-item) { margin-bottom: 18px; }
.agent-form :deep(.el-form-item__label) {
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-2);
  padding-bottom: 6px;
  line-height: 1.4;
}
.agent-form :deep(.el-form-item__label::before) { font-size: 14px; }

/* 分区标题：左侧一根主色竖条 */
.section-title {
  display: flex;
  align-items: center;
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text);
  margin-bottom: 16px;
}
.section-title::before {
  content: '';
  display: inline-block;
  width: 4px;
  height: 16px;
  background: var(--color-primary);
  margin-right: 8px;
  border-radius: 2px;
}

/* 分区之间的分隔线 */
.divider {
  height: 1px;
  background: var(--color-border);
  margin: 4px 0 20px;
}

/* ===== SKILL / MCP 子页签 ===== */
.tab-container {
  display: flex;
  border-bottom: 1px solid var(--color-border);
  margin-bottom: 12px;
}
.tab-btn {
  padding: 10px 16px;
  font-size: 14px;
  font-weight: 500;
  color: var(--color-text-3);
  background: none;
  border: none;
  cursor: pointer;
  position: relative;
  transition: color 0.2s;
}
.tab-btn:hover { color: var(--color-text); }
.tab-btn.active { color: var(--color-primary); }
.tab-btn.active::after {
  content: '';
  position: absolute;
  bottom: -1px;
  left: 0;
  width: 100%;
  height: 2px;
  background-color: var(--color-primary);
  border-radius: 2px;
}

/* 已选中的标签 */
.selected-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
  min-height: 24px;
}
.tag {
  display: inline-flex;
  align-items: center;
  padding: 4px 10px;
  border-radius: 4px;
  font-size: 12px;
  border: 1px solid var(--color-border-glow);
  background: rgba(0, 212, 255, 0.10);
  color: var(--color-primary);
}
.tag-close {
  margin-left: 6px;
  cursor: pointer;
  font-size: 14px;
  line-height: 1;
  color: inherit;
  opacity: 0.6;
}
.tag-close:hover { opacity: 1; }
html[data-theme="light"] .tag {
  background: #e8f3ff;
  border-color: #b3d4ff;
  color: #1677ff;
}

/* ===== 下拉候选项 ===== */
.w-full { width: 100%; }
.opt-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}
.opt-name {
  font-size: 13px;
  color: var(--color-text);
  flex-shrink: 0;
}
.opt-desc {
  font-size: 11.5px;
  color: var(--color-text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* 已失效的绑定项 */
.opt-missing { color: var(--color-danger); text-decoration: line-through; }

/* Skill 描述 tooltip：teleport 到 body，需 :global 限定。
   多行展示，最多 5 行（1.6 行高 × 5 = 8em），超出在气泡内滚动 */
:global(.skill-desc-tip) {
  max-width: 320px;
  max-height: 8em;
  line-height: 1.6;
  overflow-y: auto;
  white-space: pre-wrap;
  word-break: break-word;
}
:global(.skill-desc-tip::-webkit-scrollbar) {
  width: 6px;
}
:global(.skill-desc-tip::-webkit-scrollbar-thumb) {
  background: rgba(148, 163, 184, 0.4);
  border-radius: 3px;
}

/* ===== 表单提示 ===== */
.form-tip {
  width: 100%;
  font-size: 12px;
  color: var(--color-text-3);
  margin-top: 6px;
  line-height: 1.5;
}
.form-tip code { color: var(--color-primary); }

/* ===== 底部按钮 ===== */
.dlg-footer {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 10px;
}
</style>
